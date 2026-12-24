# Depth Cue Integration Plan (Stage C — Design Proposal Only)

> **Status:** Planning document only — **no runtime behavior or speech changes are implemented.**  
> **Model:** `depth-anything/Depth-Anything-V2-Small-hf` (Apache-2.0, relative inverse depth: bigger = closer, **not** calibrated metres).

---

## 1. Observed Runtime Context & Non-Negotiable Constraints

Measured in `.venv` via [tools/depth_benchmark.py](../tools/depth_benchmark.py):
- **CPU (`torch 2.16.0+cpu`):** `median = 381.5 ms`, `p95 = 405.1 ms` (`width=384` and `width=256`, because `AutoImageProcessor` resizes internally to the model's ViT grid). Too slow for inline main-loop execution on CPU-only laptops without a separate worker process.
- **GPU (`NVIDIA GeForce RTX 5050 Laptop GPU`, `torch 2.14.1+cu130`, `cuda:0`):** `median = 32.1 ms`, `p95 = 66.8 ms` (`width=384`), well under the `150 ms` per-call budget once warmed up at startup (`DepthOverlay.warmup()`).

Any future integration beyond Stage B's debug overlay must preserve SENSE's core invariants:
1. **Opt-in by default:** Remains off unless `SENSE_DEPTH=on`. When off, speed, memory, and spoken output remain identical to baseline.
2. **No safety degradation:** Depth may never delay, replace, or suppress [hazards.py](../hazards.py) (`LoomingDetector`, `ApproachTracker`), [continuity.py](../continuity.py) (`ObjectContinuity` proximity alerts), or [notifier.py](../notifier.py) `P1` safety warnings (`notifier.safety_clear()` stays authoritative).
3. **No new threads:** Inference stays synchronous on CUDA GPUs (throttled and guarded by the `150 ms` budget) or moves to a separate child process (like `tesseract` in `ocr/ocr_engine.py`) if CPU-only support is required later.
4. **Honest units:** Because Depth Anything V2 produces **affine-invariant inverse relative depth** (arbitrary scale and shift per frame), it must **never** be spoken directly as feet or metres without a per-frame geometric anchor.

---

## 2. Proposal A: Cross-Checking `distance.Estimate` ([distance.py](../distance.py))

Today [distance.py](../distance.py) estimates distance using a pinhole camera model and assumed physical sizes (`OBJECT_SIZES`, `OBJECT_AXES`, `EYE_DISTANCE`, `PERSON_STANDING`, `PERSON_UNKNOWN_POSTURE`), returning an `Estimate(metres, low, high, cue, upper_bound_only)`. That fails silently when an object's real size is atypical (e.g., a small toy chair, a wide monitor, a child vs. an adult) or when a wall poster depicts a person/object.

### Proposed additive cross-checks (no safety-threshold changes)
1. **Interior region sampling per YOLO box:**
   - Given a bounding box `(x1, y1, x2, y2)` and the latest cached depth map (valid only if `< 0.5 s` old and camera did not rotate rapidly since it was computed), crop the inner **50% width × 50% height** of the box to exclude background pixels leaking around silhouettes.
   - Use the **65th–75th percentile** (closer-biased robust statistic) `d_rel(box)` instead of the raw mean, reducing background bleed through chair legs or railings.
2. **Cross-object ordinal consistency check (scale-free):**
   - For pairs of visible objects `(A, B)` that both have finite `Estimate.metres` in the same frame:
     - `distance.Estimate` says `A` is clearly closer when `A.metres < 0.70 * B.metres`.
     - Relative depth disagrees if `d_rel(A)` is meaningfully *smaller* (farther) than `d_rel(B)` by a noise margin (e.g., `d_rel(A) < d_rel(B) - margin`, where `margin` scales with map range `hi - lo`).
   - **Action on disagreement (uncertainty widening only):** Mark `A` (or whichever relies on weaker size assumptions, e.g., `"object size"` vs. `"eyes"`) as inconsistent: widen `[est.low, est.high]` (or return `"distance unclear"` for voice Q&A via `distance.phrase(est)`). **Never** raise `est.low` above existing `continuity.py` proximity triggers or silence a close warning.
3. **Anchored sanity bound from trusted cues:**
   - When a frame contains at least two anchors with known tight uncertainty (such as `"eyes"` at `±10%` or an unclipped `"door"` height at `±8%`), fit a constrained monotone inverse mapping `1 / D ≈ a * d_rel + b` (`a > 0`) strictly as a sanity check on secondary objects (`table`, `plant`, `tv`, `bottle`). If predicted depth contradicts `est.metres` by `> 2×`, widen `[est.low, est.high]` downwards (closer) or fall back to `"distance unclear"` in Q&A.
4. **Corroborating clipped objects (`upper_bound_only=True`):**
   - When `clipped_edges()` forces `Estimate(..., upper_bound_only=True)`, `continuity.py` already handles close cut-off tracking via uncut axes. Depth can optionally annotate HUD/debug logs (`close` vs `far` relative percentile) without changing `NEAR_M = 1.5` or `REARM_M = 2.8`.

---

## 3. Proposal B: Cautious `"Something Close Ahead"` Cue for Unnamed Obstacles

### Gap covered
- [hazards.py](../hazards.py) uses `LoomingDetector` (dense Farneback divergence on a `160×120` center crop) and `ApproachTracker` (YOLO box growth).
- Stationary low-texture obstacles (plain furniture backs, boxes, pillars) or obstacles already right in front of the user when they stop turning produce weak/zero optical flow divergence until the user walks quickly straight toward them.

### Proposed conservative trigger
1. **Center-corridor geometry:**
   - Sample a central forward band (e.g., `x` in `[0.30*W, 0.70*W]`, `y` in `[0.25*H, 0.75*H]`). Excluding the bottom 25% of the frame is critical so the floor immediately ahead of the user's feet does not constantly read as a close obstacle.
   - Sample a left/right peripheral reference ring (`[0.25*H:0.75*H]` outside `[0.20*W:0.80*W]`).
2. **Relative foreground prominence (per-frame scale-invariant):**
   - Normalize relative to the frame's dynamic range `span = p95 - p5` (abstain if `span < min_span`).
   - Measure `prominence = (p80(center_corridor) - median(peripheral_ref)) / span`. High prominence indicates an object jutting significantly closer in the walking path than the room sides/background.
3. **Persistence & camera-motion gating:**
   - Stage B runs only when `not is_camera_moving` (`camera_speed <= 3.0`) for debugging. For live walking cues, Stage C would either need low-yaw gating (so panning left/right does not trigger) or run every `5–10` frames on GPU during straight walking (`abs(camera_dx)` small).
   - Require `prominence > thresh` on **2–3 consecutive depth evaluations** before emitting a cue.
4. **Spoken output & strict priority protection:**
   - Push only through [notifier.py](../notifier.py) using **uncertain phrasing** such as:
     - `"Something may be close in front of you."`
   - **Must not crowd real alarms:**
     - Gate emission on `notifier.safety_clear(quiet_after_p1_s=3.0)` (silence itself whenever `LoomingDetector` or `continuity.py` has a recent/pending `P1` alert).
     - Enqueue at `P2` (or `P1` only with strict suppression against any existing `P1` alert keys and a long cooldown `>= 12–15 s`, never setting `last_p1_at` in a way that blocks guidance/speech needlessly).
     - Never disable or delay `LoomingDetector` (`TTC_ALERT_S = 1.2`) or `ApproachTracker`.

---

## 4. Failure Analysis

| Scenario | Why Depth Anything V2 Fails | Risk if Unchecked | Required Mitigation |
| --- | --- | --- | --- |
| **Glass (doors, windows, partitions)** | RGB monocular depth is trained on visual appearance behind transparent glass, so depth predicts the far room beyond the pane. | False sense of open space centimeters from a glass door. | **Never** treat low relative depth as `"path is clear"`. Rely on `SceneHazardDetector` handles/frames and explicit user disclaimer; glass remains an expected blind spot. |
| **Mirrors** | Mirrors reflect realistic perspective and room depth; monocular depth predicts a hallway extending through the wall. | Missed wall/mirror collision or false distance anchor from mirrored objects/people. | Ignore/down-weight cues inside frame-like wall rectangles or when a detected `"person"` mirrors the user's own camera motion; never reassure clear path. |
| **Dark scenes / very dim rooms** | Low-light sensor noise, motion blur, and crushed shadows destroy edges; relative depth flickers or invents random foreground blobs. | Noisy false `"something close ahead"` warnings in dim corridors. | Check frame brightness (`gray.mean()`, aligned with `tools/doctor.py` dim-light check `< 45/255`). Skip depth cross-checks and obstacle cues whenever luma falls below a minimum floor (e.g., `< 35/255`). |
| **Blank walls** | With visible floor/ceiling corners, ViT context often estimates a smooth planar wall well. **Close up** (`< 1 m`) when a featureless wall fills 100% of the frame, all perspective/boundary cues vanish and depth contrast collapses or drifts arbitrarily. | Either silent failure right before contact or jittering distances on blank plaster. | Track local gradient / Canny edge density plus global depth span `p95 - p5`. When both edge density and depth span collapse (uniform close frame), abstain from depth output and let `LoomingDetector` / user cane handle it without false confidence. |
| **Glossy floors / strong shadows / ceiling tilt** | Mirrors of ceiling lights on polished tile or downward camera pitch put bright depth gradients on the floor itself. | Repeated false `"something close ahead"` alerts while looking slightly downward. | Exclude the bottom `20–25%` floor strip from obstacle triggers and gate against vertical pitch bias (compare upper vs. lower row slope). |

---

## 5. Evaluation Gate Before Any Future Implementation

Before implementing Proposal A or B behind feature flags (`SENSE_DEPTH_CROSSCHECK`, `SENSE_DEPTH_OBSTACLE`), record held-out validation clips with ground-truth tape distances covering:
1. Plain walking turns (confirm zero `"something close ahead"` false positives).
2. Unlabelled cardboard box / low table / blank wall approach (measure warning distance and lead time vs. `LoomingDetector` alone).
3. Glass door, mirror, and `< 35/255` dark corridor clips (confirm safe abstention / no crashes).
4. Main-loop FPS telemetry ensuring `depth` runs keep `p95` loop time within frame budget on target hardware.
