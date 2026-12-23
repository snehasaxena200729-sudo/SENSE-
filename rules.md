# rules.md: SENSE guardian dashboard \& story-page redesign

Read this file completely before every task. If a task conflicts with a rule here, stop and ask.

## 1\. What this is \& build order

SENSE is an offline assistive system for blind and low-vision people. The **guardian dashboard** (`portal/`) is used by a caretaker, often worried, often on a phone. It must stay clear, calm and reliable.

We are building this in **two connected parts** with a cohesive, hand-painted watercolour and gold-ink storybook aesthetic, where **clarity and safety always come before beauty**:

1. **Part A — Scroll-Through Story Opening Page (First):** An interactive, scrollable storybook landing experience (inspired by editorial luxury scroll-stories on warm cream paper with feathered watercolour edges and subtle gold-ink parallax). As the user scrolls through the 5 short chapters of *Sunny \& Dadaji*, the story introduces SENSE's core capabilities and transitions smoothly into the Caretaker Dashboard (or Login).
2. **Part B — Guardian Dashboard Redesign (Second):** Apply the exact same warm-paper, deep-brown ink, sage, and gold-line visual system across all existing dashboard views (`overview`, `live`, `people`, `memory`, `sos`, `reminders`, `settings`, `login`), tying each view back to its corresponding story chapter.

**Story \& characters:**

* **Sunny:** A calm, friendly golden retriever guide dog wearing a tan guide-dog harness and a **muted sage-green neck scarf with "Sense" written on it** (**no sunglasses**). Sunny is a friendly symbol only—never claim SENSE replaces a guide dog or a cane.
* **Dadaji:** An elderly Indian man in his late 70s with white hair and a short white moustache, wearing **square/rectangular dark black blind glasses**, a cream kurta, and a soft brown cardigan, seated in a modern electric wheelchair with a folded white cane.
* **Meera:** Dadaji's daughter (\~40, shoulder-length dark hair, muted teal cardigan), checking in calmly from her laptop far away.

**5 Story Chapters (mapped to dashboard views):**

1. *Morning* — Dadaji wakes by the window; Sunny sits beside his chair. (Opening / Login)
2. *Find it* — Dadaji can't find his keys; Sunny rests his nose on them with gold sparkles. (Memory view)
3. *Who's there* — The front door opens to a familiar visitor; Sunny's tail wags. (People view)
4. *Take me there* — Sunny walks ahead down the hallway with a warm gold glow on the floor as Dadaji follows toward the kitchen. (First-run welcome / Navigation)
5. *Someone's watching over* — Meera sits calmly at her laptop with a gold-ink vignette of home floating above, transitioning into the Closing Banner \& Dashboard entry. (Overview)

## 2\. Hard technical limits (from the repo; do not work around them)

* The server sends this Content-Security-Policy (`portal/server.py`):
`default-src 'self'; img-src 'self' blob: data:; style-src 'self'; script-src 'self'; connect-src 'self'; font-src 'self'; object-src 'none'`

  * **No inline `<style>` tags and no `style="..."` attributes in HTML or in strings JS inserts.** Use CSS classes in `portal/static/css/`. In JS, set dynamic styles only via `element.style.property = ...` (e.g. scroll-linked `transform`/`opacity`) or by toggling classes—never `setAttribute('style', ...)`.
  * **No inline scripts, no CDN links, no remote fonts, no remote images, no analytics.** Everything is served from `portal/static/`.
  * Do NOT loosen the CSP. `portal/tests/test\\\_portal.py` asserts it.
* Only files under `portal/static/` are served. Put art in `portal/static/img/story/`, fonts in `portal/static/fonts/`.
* **No build step.** Plain HTML, CSS, and ES modules (like `portal/static/js/app.js` today). No npm, React, Tailwind, or bundlers.
* **Do not edit Python** (`portal/api.py`, `portal/server.py`, `portal/auth.py`, `portal/db.py`) except to add tests. The front end only calls endpoints that already exist (see `portal/static/js/api.js`). If you think a new endpoint is needed, stop and ask.
* Keep the view structure: `overview, live, people, memory, sos, reminders, settings, login`, hash routing (`#/overview`). The story opening page should live as the entry overlay/route (e.g. `#/story` or initial session view) that leads cleanly into `#/login` or `#/overview`.
* Do not read, print, or commit `sense\\\_memory.db`, `private\\\_data/`, face photos, tokens, or passwords.





Animation Direction — Diorama Storybook Feel (Vanilla JS/CSS, CSP-Safe):

Replicate the calm, luxury editorial motion feel of a layered watercolour storybook diorama—not a standard vertical scrolling webpage:



Sticky Diorama Stage (No Normal Vertical Scroll Feed):



Use a tall scroll track (550vh) with a single position: sticky; top: 0; height: 100vh; overflow: hidden viewport.



Drive everything from one requestAnimationFrame loop with heavy lerp smoothing: smoothProgress += (rawProgress - smoothProgress) \* 0.06 (slower, more weighted than default scroll).



Depth-Glide Scene Transitions (0.0 → 1.0 across 5 chapters + closing banner):



Outgoing scene: gently scales forward (1.0 → 1.05) while fading opacity: 1 → 0.



Incoming scene: glides forward into focus (0.95 → 1.0) while fading opacity: 0 → 1.



Apply a soft CSS mask-image: radial-gradient(...) to each scene so its edges melt seamlessly into --paper (#F7F1E5) with zero hard rectangular boxes.



Subtle Pointer Parallax (Desktop only, disabled on touch \& reduced-motion):



Track normalized mouse position (-1 to +1), lerp it smoothly (0.05), and apply micro-translations: background scene ±6px, foreground text ±3px, floating gold-ink stars/ribbon ±14px.



Continuous Gold Dust Atmosphere:



Keep one persistent, slow-drifting layer of \~20–25 tiny gold dust motes/stars (opacity pulsing gently between 0.2 and 0.6) across the entire story so chapter transitions feel continuous. Pause when document.hidden is true.



Scroll-Driven Sunny Walk \& Chapter Pacing:



Advance sunny-walk 1 frame per 60px of scroll while moving; cross-fade to sunny-sit 250ms after scrolling stops.



Chapter serif title and 1-line caption fade in 150ms after the scene crosses opacity: 0.6, using cubic-bezier(0.22, 1, 0.36, 1) over 750ms.



Strict Guardrails:



Animate transform and opacity only via element.style.transform / element.style.opacity (zero inline style="..." HTML attributes).



Keep the SOS button and Skip to Dashboard button pinned, crisp, and unaffected by any parallax or fade.



Under prefers-reduced-motion: reduce, disable the lerp loop, pointer parallax, and gold dust; show clean static chapters with simple Next/Previous buttons.



Show me the exact chapter progress ranges and layer z-index plan before writing code.



## 3\. Safety rules for the UI

* **SOS must be reachable in one tap from every screen**, on mobile and desktop, at all times—**including on the scroll-through story page and during any animation**. Never hide it behind a menu or intro.
* **Always include a persistent "Skip to Dashboard" button** on the story page (reachable by keyboard/tap immediately) so a worried caretaker is never trapped in the story.
* **Alerts (SOS, unknown person, camera lost) always outrank decoration.** They appear immediately, are never delayed by an animation, use colour AND an icon AND words (never colour alone), and keep `role="status"` / `aria-live` behaviour that exists today.
* Never write text that promises safety ("safe", "path is clear", "all good"). Say what was seen and when. Show "last updated" times so stale data is visible as stale.
* Show errors plainly ("Camera connection lost 2 min ago"). Sunny may appear in empty or loading states, never in alert states.
* Do not change what any alert says or when it fires. Only how it looks.

## 4\. Accessibility (the audience includes older and low-vision guardians)

* Text contrast at least 4.5:1; large text and UI parts at least 3:1. Compute it; do not guess. **Gold is decoration only, never text.**
* Body text at least 16px. Tap targets at least 44x44px. Visible focus rings. Fully keyboard-operable (including scrolling/stepping through story chapters). Keep the skip link.
* Respect `prefers-reduced-motion: reduce`: disable scroll-linked parallax, walk-cycle loops, and sparkle particles; show clean static story panels or jump straight to the dashboard.
* Every image that carries meaning has descriptive `alt` text. Decorative images (sparkles, ribbons, paw prints, sunbeams) use `alt=""` and `aria-hidden="true"`.
* The page must be fully usable with images blocked or still loading.

## 5\. Motion, scroll-story behaviour, and performance

* Animate only `transform` and `opacity` (use `IntersectionObserver` and `requestAnimationFrame` for scroll progress). No layout-thrashing animation. Cap sparkle/particle effects at \~40 items and pause them when the tab is hidden (`document.hidden`).
* **Session behaviour:** Show the scroll-through story page **once per browser session** (`sessionStorage`, wrapped in `try/catch`), with a subtle "Replay story" link in the dashboard header/settings. Never delay API loading: start dashboard data requests in the background while the user scrolls or skips.
* Art budget: each scene image at most 250 KB as WebP, total story art at most 2.5 MB. Convert PNG to WebP with a one-off script in `tools/` (Pillow), not at runtime. Use `loading="lazy"` for scenes below the fold, and set explicit `width`/`height` to avoid layout shifts.
* Text is real HTML text, never baked into images.
* Test on a throttled mobile viewport (\~390px wide), not just a desktop window.

## 6\. Design tokens (define once as CSS variables in `portal/static/css/tokens.css`)

Warm paper, deep-brown ink, muted sage, and gold line-work. Starting values (verify contrast, then adjust):

```css
:root {
  --paper: #F7F1E5;
  --paper-2: #EFE5D2;
  --card: #FBF7EE;
  --ink: #2E2418;
  --ink-soft: #5A4B38;
  --sage: #6E8578;         /\\\* scarf / calm accent — verify contrast before using for UI \\\*/
  --gold: #B8913F;         /\\\* decoration only \\\*/
  --gold-bright: #D9B45A;  /\\\* decoration only \\\*/
  --alert: #B3261E;
  --ok: #3F6B3A;
  --info: #2F5D7C;
}
```

* Headings: a free serif (Cormorant Garamond or EB Garamond, SIL OFL) bundled as `.woff2` in `portal/static/fonts/` with its licence file. Data, tables, forms: system sans-serif stack for legibility.
* If you cannot download a font, stop and ask me to place the file. Fallback stack: `Georgia, 'Times New Roman', serif`.
* Subtle paper grain and watercolour edges may use an SVG filter or a small tiled WebP. No heavy full-screen filters on the live view.

## 6B. Anti-AI Aesthetic \& Craft Rules (Mandatory)

The dashboard and story page must look like a **bespoke, human-crafted editorial web product**—never like a generic AI-generated SaaS template. Reject every LLM UI cliché:

* **No "AI slop" styling:** Zero purple/blue/neon gradients, zero glassmorphism (`backdrop-filter: blur`), zero glowing borders, zero heavy drop shadows, zero floating 3D cards, and zero dark-mode-SaaS clichés.
* **No generic bento-box / template grids:** Avoid uniform, over-padded, equal-height KPI cards with giant numbers and meaningless trend arrows. Let content hierarchy and editorial spacing drive the layout—like a calm, well-typeset printed notebook or care journal.
* **No AI sparkle/robot iconography:** Never use generic four-point "AI magic" sparkle icons on buttons, headers, or labels (metallic-gold stars belong *only* in the watercolour story art, never as UI chrome). Use restrained, thin-stroke, utilitarian icons only where they genuinely aid clarity.
* **No pill-badge clutter:** Do not wrap every status, timestamp, or tag in colourful rounded pills. Use crisp typography, subtle hairline rules (`1px solid`), and quiet alignment instead.
* **Human, grounded microcopy:** Write plain, calm, everyday language—never hype, filler taglines, or robotic "AI-powered insights" phrasing. No emojis in the UI.
* **Tactile paper-and-ink discipline:** Rely on warm paper tones (`--paper`, `--card`), crisp `1px` borders, generous whitespace, deliberate serif/sans contrast, and restrained hover states (subtle ink/border shifts, never bouncy scale-up animations).

## 7\. Art assets

* Art is generated by me and placed in `portal/static/img/story/`. Expected files:

  * **5 Story Scenes (16:9):** `scene1-morning`, `scene2-find`, `scene3-door`, `scene4-hallway`, `scene5-caretaker`
  * **Sunny Sprites (on pure white):**

    * `sunny-sprites` (5-pose sheet: sitting upright, head tilted, tail wag A, tail wag B, asleep) — or sliced into `sunny-sit`, `sunny-tilt`, `sunny-tail-a`, `sunny-tail-b`, `sunny-asleep`
    * `sunny-walk` (4-frame side-profile walk-cycle sheet for scroll-linked trotting)
  * **Parallax \& Decorative Sheet (on pure white):** `scroll-decor` (gold light ribbon, stars, paw prints, corner sunbeam — slice or crop via CSS/Pillow)
* Sprites and decorative assets on white backgrounds: blend onto `--paper` with `mix-blend-mode: multiply` in CSS (or transparent WebP via a one-off Pillow script in `tools/`).
* **If an expected file is missing, the UI must still work**: use a CSS-only gold line-art fallback. Never show a broken-image icon.
* Do not generate, download, or embed any other artwork, logos, or brand material. No artwork copied from other websites.

## 8\. Working process

1. New branch `dashboard-redesign`. Never touch `main`.
2. Before any edit: run `python tools/run\\\_checks.py` and `python -m unittest discover -s tests -v` and save the failing list to `docs/BASELINE\\\_dashboard.txt` (do not commit). Failures may not increase. Portal tests must keep passing.
3. One stage at a time (Stage 1: tokens, fonts \& story-page scaffold; Stage 2: scroll-story scenes, sprites \& parallax; Stage 3: dashboard layout \& overview; Stage 4: remaining views \& polish). Show a short plan, wait for my OK, then build.
4. After each stage: run the checks, start the portal, open every view (including the story page) at desktop (1280px) and phone (390px) widths, and save screenshots to `docs/screens/<stage>/` (do not commit). Describe anything that looks wrong.
5. Keep each change small and reviewable. No unrelated refactors. Preserve the data shown on each view.
6. Add tests for anything testable (static files exist and are served, CSP unchanged, no inline `style=`/`<style>`/inline `<script>` in `portal/templates/` and `portal/static/js/`).
7. At the end of each stage report: what changed, what you verified, and what you could NOT verify (real phone, real screen reader, real camera feed).

## 9\. Definition of done for a stage

* Checks and portal tests pass with no new failures; CSP unchanged.
* No console errors, no CSP violations in the browser console.
* Reduced-motion mode tested.
* Contrast numbers listed for text and key components.
* SOS reachable in one tap on every view (including the story page) at both widths.
* Visual audit passed: zero AI-template clichés (no gradients, glassmorphism, neon glows, sparkle UI icons, or generic SaaS bento cards); looks cohesive with the hand-painted storybook aesthetic.
* Screenshots saved and described honestly, including flaws.

