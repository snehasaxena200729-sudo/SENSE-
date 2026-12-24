"""
hardware.py - use the computer SENSE is running on

A laptop with an NVIDIA card can run bigger, more accurate models and still be
faster than a MacBook running the small ones, so the models are chosen here
from what the machine has. Without an NVIDIA card every choice is the old one.

                        no NVIDIA card        NVIDIA card
    objects             yolov8s               yolo26m
    doors and stairs    yolov8n-oiv7          yolov8m-oiv7
    while moving        every 3rd frame       every frame

Measured on 24 Dec 2026 (RTX 5050 laptop) at SENSE's own thresholds:
  * objects, 400 COCO val2017 photos: 44.6% -> 52.0% found, wrong boxes 236 -> 222,
    8.8 -> 13.2 ms per picture
  * Open Images validation photos: stairs 6 -> 19 of 45 found, doors 47 -> 72 of 286,
    wrong boxes on 200 rooms without doors or stairs 0 -> 1, 7.8 -> 14.5 ms

SENSE_GPU_MODELS=off keeps the small models (also used when the card has less
than MIN_FREE_MB free, for example while a game is open).
"""
import os
import sys

SMALL = {"objects": "yolov8s.pt", "scene": "yolov8n-oiv7.pt"}
LARGE = {"objects": "yolo26m.pt", "scene": "yolov8m-oiv7.pt"}
MIN_FREE_MB = 1200          # both large models together use about 600 MB
CV_THREADS = 8              # one per performance core: 24 threads were slower (face check 17.7 -> 14.1 ms)


def gpu_free_mb(torch_mod=None):
    """Free memory on the NVIDIA card in MB, or 0 without one. Never raises."""
    try:
        if torch_mod is None:
            import torch as torch_mod
        if not torch_mod.cuda.is_available():
            return 0
        return int(torch_mod.cuda.mem_get_info()[0] / 1e6)
    except Exception:                      # noqa: BLE001
        return 0


def use_large_models(free_mb, env=None):
    env = os.environ if env is None else env
    if str(env.get("SENSE_GPU_MODELS", "on")).strip().lower() in ("off", "0", "no", "false"):
        return False
    return free_mb >= MIN_FREE_MB


def load_detector(kind, large, load, log=print):
    """The detector for "objects" or "scene". If the large one can't be loaded
    (not downloaded yet and no internet), the small one is used as before."""
    if large:
        try:
            return load(LARGE[kind])
        except Exception as e:             # noqa: BLE001
            log(f"⚙️ {LARGE[kind]} could not be loaded ({e}); using {SMALL[kind]}.")
    return load(SMALL[kind])


def detector_options(large):
    """Half precision on the NVIDIA card: the same boxes, about 2 ms sooner."""
    if not large:
        return {}
    try:
        from ultralytics.cfg import DEFAULT_CFG_DICT
        return {"quantize": 16} if "quantize" in DEFAULT_CFG_DICT else {"half": True}
    except Exception:                      # noqa: BLE001
        return {}


def warm_up(models, options=None, shape=(720, 1280, 3), log=print):
    """Run each detector on a blank picture before the camera starts. The first
    run on the card takes far longer than the rest; it must not be the first warning."""
    import numpy as np
    blank = np.zeros(shape, np.uint8)
    for m in models:
        if m is None:
            continue
        try:
            for _ in range(2):
                m.predict(blank, verbose=False, **(options or {}))
        except Exception as e:             # noqa: BLE001
            log(f"⚙️ Warm-up skipped ({e})")


def tune_process(cv2_module=None):
    """Ask Windows to treat SENSE as a real-time program, not background work.

    Above-normal priority, no power throttling (Windows otherwise may move a
    program whose window is behind another one to the slow cores), and 1 ms timers.
    Returns the names of what worked; does nothing on other systems."""
    done = []
    if cv2_module is not None and (os.cpu_count() or 1) > CV_THREADS:
        cv2_module.setNumThreads(CV_THREADS)
        done.append("threads")
    if sys.platform != "win32":
        return done
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        me = wintypes.HANDLE(k32.GetCurrentProcess())
        if k32.SetPriorityClass(me, 0x00008000):              # ABOVE_NORMAL_PRIORITY_CLASS
            done.append("priority")

        class Throttling(ctypes.Structure):
            _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
        # 0x1 execution speed, 0x4 ignore timer resolution; StateMask 0 = never throttle
        state = Throttling(1, 0x1 | 0x4, 0)
        if k32.SetProcessInformation(me, 4, ctypes.byref(state), ctypes.sizeof(state)):
            done.append("no throttling")
        if ctypes.WinDLL("winmm").timeBeginPeriod(1) == 0:
            done.append("1 ms timer")
    except Exception:                      # noqa: BLE001  speed only, never a reason to stop
        pass
    return done
