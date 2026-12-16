"""Clear spoken messages when listening fails (listener thread helper).

Before this module every listener failure was spoken as "Sorry, I had trouble
hearing that." That is fine for one bad recording, but when the microphone
itself cannot be opened (unplugged headset, no microphone permission for
Terminal, another app holding it) the user pressed space again and again and
heard the same sentence each time with no way to fix it.

``EarErrors`` tells the two cases apart:

* stage "mic"        -> the microphone could not be opened or read.
* stage "transcribe" -> the recording worked but speech recognition failed.

After ``MIC_GUIDE_AFTER`` microphone failures in a row it adds what to check.
A successful recording resets the count. It never raises and keeps no audio.
The exception is printed to the console for debugging, never spoken.
"""

MIC_GUIDE_AFTER = 2

TRANSCRIBE_FAIL = "Sorry, I had trouble understanding that. Please try again."
MIC_FAIL = "Sorry, I couldn't use the microphone. Press space to try again."
MIC_GUIDE = ("I still can't use the microphone. Check that it is connected, and that "
             "Terminal is allowed to use it in System Settings, Privacy and Security, "
             "Microphone. Obstacle warnings still work.")


class EarErrors:
    def __init__(self, guide_after=MIC_GUIDE_AFTER):
        self.guide_after = guide_after
        self.mic_failures = 0

    def ok(self):
        """The microphone recorded something: forget earlier mic failures."""
        self.mic_failures = 0

    def sentence(self, stage, error=None):
        """Sentence to speak for a failure at ``stage`` ("mic" or "transcribe")."""
        try:
            print(f"Ear note: {stage} failed: {type(error).__name__ if error else 'unknown'}: {error}")
        except Exception:  # noqa: BLE001 - printing must never break listening
            pass
        if stage == "mic":
            self.mic_failures += 1
            if self.mic_failures >= self.guide_after:
                return MIC_GUIDE
            return MIC_FAIL
        return TRANSCRIBE_FAIL
