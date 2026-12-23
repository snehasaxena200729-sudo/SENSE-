"""
speech_worker.py - one Windows voice, kept ready

Before, every sentence started a new PowerShell and loaded the Windows voice
again, so "Stop" was spoken about half a second after SENSE decided to say it.
SpeechWorker starts that program once and sends it sentences.

    worker = SpeechWorker(); worker.start()
    handle = worker.say("Stairs ahead", sapi_rate=0, winrt_rate=1.0, voice=None)
    handle.poll()        None while talking, 0 when finished (like subprocess.Popen)
    handle.terminate()   stop talking now

A sentence is never lost: say() returns None when the worker is not ready, and
the caller then starts the old one-sentence program. If the worker takes a
sentence but has not begun it after START_LIMIT_S, poll() starts the old
program itself and the worker is replaced.

The default sound device is chosen again for every sentence, so earphones that
are connected while SENSE runs are used from the next sentence.
"""
import base64
import subprocess
import threading
import time

START_LIMIT_S = 1.5

# stdin:  S <id> <sapi rate> <winrt rate> <voice, base64 or -> <text, base64>   |   C (stop talking)
# stdout: R (ready)   |   B <id> (began)   |   D <id> (finished or stopped)
_CSHARP = r"""
using System; using System.IO; using System.Media; using System.Speech.Synthesis; using System.Threading;
public static class SenseVoice {
  static readonly object gate = new object();
  static readonly SpeechSynthesizer s = new SpeechSynthesizer();
  static string defaultVoice; static string current; static SoundPlayer player; static Timer timer;
  static void Out(string m) { lock (gate) { Console.Out.WriteLine(m); Console.Out.Flush(); } }
  public static void Init(int volume) {
    defaultVoice = s.Voice.Name; s.Volume = volume;
    s.SpeakStarted += (o, e) => Out("B " + current);
    Out("R");
  }
  public static bool Has(string v) {
    foreach (InstalledVoice i in s.GetInstalledVoices()) if (i.Enabled && i.VoiceInfo.Name == v) return true;
    return false;
  }
  public static void Stop() {
    s.SpeakAsyncCancelAll();
    int n = 0; while (s.State != SynthesizerState.Ready && n++ < 100) Thread.Sleep(2);
    if (timer != null) { timer.Dispose(); timer = null; }
    if (player != null) { player.Stop(); player = null; }
    if (current != null) { Out("D " + current); current = null; }
  }
  public static void Say(string id, int rate, string voice, string text) {
    Stop(); current = id;
    s.SetOutputToDefaultAudioDevice();
    string want = String.IsNullOrEmpty(voice) ? defaultVoice : voice;   // PowerShell passes null as empty text
    if (s.Voice.Name != want) s.SelectVoice(want);
    s.Rate = rate;
    Prompt p = new Prompt(text);
    EventHandler<SpeakCompletedEventArgs> done = null;
    done = (o, e) => { if (e.Prompt != p) return; s.SpeakCompleted -= done; Out("D " + id); };
    s.SpeakCompleted += done;
    s.SpeakAsync(p);
  }
  public static void PlayWav(string id, byte[] wav, int volume) {
    Stop(); current = id;
    int bytesPerSecond = BitConverter.ToInt32(wav, 28);
    int ms = (int)(1000L * (wav.Length - 44) / Math.Max(1, bytesPerSecond));
    if (volume > 0) { player = new SoundPlayer(new MemoryStream(wav)); player.Play(); }
    Out("B " + id);
    timer = new Timer(_ => Out("D " + id), null, ms, Timeout.Infinite);
  }
}
"""

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$src = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('@CS@'))
Add-Type -TypeDefinition $src -ReferencedAssemblies System.Speech, System
function Dec($b) { [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b)) }
$ws = $null; $m = $null
function OneCore($id, $rate, $name, $text) {
  if (-not $script:ws) {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime] | Out-Null
    $script:ws = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
    $script:m = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  }
  $v = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -eq $name } | Select-Object -First 1
  if (-not $v) { return $false }
  $ws.Voice = $v
  try { $ws.Options.SpeakingRate = $rate } catch {}
  $st = $m.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($ws.SynthesizeTextToStreamAsync($text))).GetAwaiter().GetResult()
  $ms = New-Object IO.MemoryStream
  [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($st).CopyTo($ms)
  [SenseVoice]::PlayWav($id, $ms.ToArray(), @VOL@)
  return $true
}
[SenseVoice]::Init(@VOL@)
while ($null -ne ($line = [Console]::In.ReadLine())) {
  $a = $line.Split(' ')
  if ($a[0] -eq 'C') { [SenseVoice]::Stop(); continue }
  if ($a[0] -ne 'S') { continue }
  $text = Dec $a[5]; $voice = $null
  if ($a[4] -ne '-') { $voice = Dec $a[4] }
  if ($voice -and -not [SenseVoice]::Has($voice)) {
    [SenseVoice]::Stop()
    $ok = $false
    try { $ok = OneCore $a[1] ([double]::Parse($a[3], [Globalization.CultureInfo]::InvariantCulture)) $voice $text } catch {}
    if ($ok) { continue }
    $voice = $null
  }
  [SenseVoice]::Say($a[1], [int]$a[2], $voice, $text)
}
[SenseVoice]::Stop()
"""


def _b64(text):
    return base64.b64encode(str(text).encode("utf-8")).decode("ascii")


class Sentence:
    """One sentence given to the worker. Looks like the Popen of the old program."""

    def __init__(self, worker, sid, fallback, now):
        self.worker, self.sid, self.fallback = worker, sid, fallback
        self.asked = now
        self.began = None                 # time the voice started
        self.finished = False
        self.stopped = False
        self.proc = None                  # the old program, if the worker failed

    def poll(self):
        if self.proc is not None:
            return self.proc.poll()
        if self.finished or self.stopped:
            return 0
        if self.began is None and (not self.worker.alive()
                                   or self.worker.clock() - self.asked > START_LIMIT_S):
            self.worker.replace()
            if self.fallback is not None:
                self.proc = self.fallback()
                return self.proc.poll()
            self.stopped = True
            return 0
        if not self.worker.alive():
            return 0
        return None

    def terminate(self):
        if self.proc is not None:
            self.proc.terminate()
        elif not self.finished:
            self.stopped = True
            self.worker.cancel()

    kill = terminate

    def wait(self, timeout=None):
        return self.proc.wait(timeout=timeout) if self.proc is not None else 0


class SpeechWorker:
    def __init__(self, exe="powershell", popen=None, volume=100, clock=time.monotonic):
        self._exe = exe
        self._popen = popen or subprocess.Popen
        self._volume = int(volume)
        self.clock = clock
        self._proc = None
        self._ready = False
        self._sentence = None
        self._next = 0
        self._restarts = 0

    def start(self):
        """Starts the voice program in the background; returns at once."""
        script = _SCRIPT.replace("@CS@", _b64(_CSHARP)).replace("@VOL@", str(self._volume))
        self._ready = False
        try:
            # the script is too long for a command line, so the program reads it from
            # its first input line; the lines after that are sentences
            boot = "iex ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadLine())))"
            proc = self._popen([self._exe, "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", boot],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, encoding="ascii", errors="replace",
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self._proc = proc
            self._send(_b64(script))
            threading.Thread(target=self._listen, args=(proc,), name="speech", daemon=True).start()
            return True
        except Exception:                  # noqa: BLE001  the old way of speaking still works
            self._proc = None
            return False

    def _listen(self, proc):
        for line in proc.stdout:
            if proc is not self._proc:
                return
            word, _, sid = line.strip().partition(" ")
            s = self._sentence
            if word == "R":
                self._ready = True
            elif s is not None and sid == str(s.sid):
                if word == "B":
                    s.began = self.clock()
                elif word == "D":
                    s.finished = True

    def _send(self, line):
        self._proc.stdin.write(line + "\n")
        self._proc.stdin.flush()

    def alive(self):
        return self._proc is not None and self._proc.poll() is None

    def ready(self):
        return self._ready and self.alive()

    def say(self, text, sapi_rate=0, winrt_rate=1.0, voice=None, fallback=None):
        """Stops the current sentence and says this one. None = use the old way."""
        if not self.ready():
            if self._proc is not None and not self.alive():
                self.replace()
            return None
        self._next += 1
        s = Sentence(self, self._next, fallback, self.clock())
        self._sentence = s
        try:
            self._send(f"S {s.sid} {int(sapi_rate)} {winrt_rate} {_b64(voice) if voice else '-'} {_b64(text)}")
        except Exception:                  # noqa: BLE001  it just ended
            self.replace()
            return None
        return s

    def cancel(self):
        try:
            if self.alive():
                self._send("C")
        except Exception:                  # noqa: BLE001
            pass

    def replace(self, limit=5):
        """End a broken voice program and start a new one (at most `limit` times)."""
        self.close()
        if self._restarts < limit:
            self._restarts += 1
            self.start()

    def close(self):
        proc, self._proc, self._ready = self._proc, None, False
        if proc is not None:
            try:
                proc.kill()
            except Exception:              # noqa: BLE001
                pass
