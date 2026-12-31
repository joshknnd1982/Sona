# checks/dectalk-pc-test.py: DECtalk PC (dectalk-pc.nix), driven the way
# speech-dispatcher drives an output module: each of its sixteen releases
# must load, list its nine voices in its own language, and say a sentence,
# with real sound (not silence) streamed to the server as it is made; and a
# stop must end the speech at once.
#
# And it must be good to listen to, with every screen reader. Until version
# 0.8.3 (December 28, 2026) all of the above passed, and yet:
#   - Some voices squealed or were broken, such as Frank in 4.6 US English.
#     So every one of the nine voices is listened to, not only the first.
#   - Orca got one word at a time, with half a second of silence behind each.
#     Orca puts a mark in front of every word, and nothing here sent any. So
#     the sentence is also sent the way Orca sends it.
#   - Between the short pieces that Cthulhu sends there was half a second of
#     silence, in German a whole second.
#   - After a pause, the rest of the text could be lost.
#
#     python3 checks/dectalk-pc-test.py PACKAGE [SOURCE]
#
# SOURCE, its download from the dtpc1 repository, must not name a Nix
# store path: Nix refuses such a download on every computer that fetches
# it fresh, and adding DECtalk PC then ends in "The change didn't work".
# A computer that already has the download never fetches it again, so
# only looking finds it (December 23, 2026).
#
# PACKAGE is the built dectalk-pc. Nothing is played: the sound comes back
# in the module's 705 AUDIO blocks, as it goes to speech-dispatcher, and is
# measured here. It needs no screen, no sound card and no network.
#
# Why it matters: a voice that loads and says nothing is a person left in
# silence, and an exit code of 0 says nothing about what was heard.

import array
import concurrent.futures
import math
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

PACKAGE = os.path.abspath(sys.argv[1])
SOURCE = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else None
MODULE = os.path.join(PACKAGE, "libexec", "speech-dispatcher-modules", "sd_dtpc1")
CONFS = os.path.join(PACKAGE, "etc", "speech-dispatcher", "modules")
SCRATCH = tempfile.mkdtemp(prefix="sona-dectalk-pc-test-")
ENV = dict(os.environ, HOME=SCRATCH, XDG_CACHE_HOME=os.path.join(SCRATCH, "cache"))
LANGUAGE = {"dtpc1-46-uk": "en-GB", "dtpc1-46-sp": "es-ES", "dtpc1-46-la": "es-MX",
            "dtpc1-46-nws-la": "es-MX", "dtpc1-46-gr": "de-DE"}
SENTENCE = {"en": "Hello. This is DECtalk, from the DECtalk PC card.",
            "es": "Hola. Esto es DECtalk, de la tarjeta DECtalk PC.",
            "de": "Hallo. Hier spricht DECtalk, von der DECtalk PC Karte."}
VOICES = ["Paul", "Betty", "Harry", "Frank", "Dennis", "Kit", "Ursula", "Rita", "Wendy"]

failures = []
passed = [0]
one_at_a_time = threading.Lock()


def check(what, ok, more=""):
    with one_at_a_time:
        if ok:
            passed[0] += 1
        else:
            failures.append(what)
            print(f"FAIL: {what} {more}")


class Module:
    """One sd_dtpc1, as speech-dispatcher runs it: its configuration file
    as its argument, the protocol on its standard input and output."""

    def __init__(self, conf):
        self.proc = subprocess.Popen([MODULE, conf], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     env=ENV)
        self.lines = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for raw in self.proc.stdout:
            self.lines.put(raw)
        self.lines.put(None)

    def send(self, *lines):
        self.proc.stdin.write("".join(line + "\n" for line in lines).encode())
        self.proc.stdin.flush()

    def line(self, timeout=60):
        try:
            raw = self.lines.get(timeout=timeout)
        except queue.Empty:
            return None
        return raw

    def until(self, final, timeout=60):
        """Lines up to one starting with final (a reply code such as
        "299 "), as text."""
        out = []
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            raw = self.line(max(0.1, end - time.monotonic()))
            if raw is None:
                break
            text = raw.decode("utf-8", "replace").rstrip("\n")
            out.append(text)
            if text.startswith(final):
                return out
        return out

    def choose(self, voice):
        self.send("SET")
        self.until("203 ", 10)
        self.send(f"synthesis_voice={voice}", ".")
        self.until("203 ", 10)

    def speak(self, text, stop_after_first=False, timeout=60, ask="STOP"):
        """Says text, and with stop_after_first asks for a STOP (or a PAUSE)
        as soon as there is sound: (events, samples, rate, seconds until the
        stop was answered or None)."""
        self.send("SPEAK")
        got = self.until("202 ", 10)
        if not got or not got[-1].startswith("202 "):
            return got, array.array("h"), 0, None
        self.send(f"<speak>{text}</speak>", ".")
        events, pcm, rate, stopped_in, asked = [], bytearray(), 0, None, None
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            raw = self.line(max(0.1, end - time.monotonic()))
            if raw is None:
                break
            if raw.startswith(b"705-sample_rate="):
                rate = int(raw.split(b"=", 1)[1])
            elif raw.startswith(b"705-AUDIO\x00"):
                pcm += unescape(raw[len(b"705-AUDIO\x00"):-1])
                if stop_after_first and asked is None:
                    asked = time.monotonic()
                    self.send(ask)
            elif raw.startswith(b"705"):
                continue
            else:
                text_line = raw.decode("utf-8", "replace").rstrip("\n")
                events.append(text_line)
                if text_line in ("702 END", "703 STOP", "704 PAUSE"):
                    if asked is not None and text_line == "703 STOP":
                        stopped_in = time.monotonic() - asked
                    break
        samples = array.array("h")
        samples.frombytes(bytes(pcm[:len(pcm) // 2 * 2]))
        if sys.byteorder != "little":
            samples.byteswap()
        return events, samples, rate, stopped_in

    def quit(self):
        try:
            self.send("QUIT")
            self.until("210 ", 10)
        except OSError:
            pass
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def unescape(body):
    """The server's escaping undone: 7Dh and the byte with bit 5 flipped."""
    out = bytearray()
    flip = False
    for b in body:
        if flip:
            out.append(b ^ 0x20)
            flip = False
        elif b == 0x7D:
            flip = True
        else:
            out.append(b)
    return out


def loudness(samples):
    if not samples:
        return 0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def shrillness(samples):
    """How high a sound is: near 0 for a hum, 2 for noise, 4 for the highest
    tone there can be. DECtalk's voices have 0.1 to 1.6 (Wendy, the breathy
    one, the most). Those that squealed had 2 to 3."""
    power = sum(s * s for s in samples)
    return sum((b - a) ** 2 for a, b in zip(samples, samples[1:])) / power if power else 0


def overloaded(samples):
    """How many samples are as loud as a number can be. A voice that is broken
    has some in every sentence, a good one has none."""
    return sum(abs(s) >= 32700 for s in samples)


def silence_behind(samples, rate):
    """Seconds of silence at the end. (DECtalk's silence is not quite 0.)"""
    n = len(samples)
    while n and abs(samples[n - 1] - samples[-1]) < 400:
        n -= 1
    return (len(samples) - n) / rate if rate else 0


def as_orca(text):
    """The text the way Orca sends it: a mark in front of every word, with the
    word's place in the text as its name."""
    words, place = [], 0
    for word in text.split(" "):
        words.append(f'<mark name="{place}:{place + len(word)}"/>{word}')
        place += len(word) + 1
    return " ".join(words)


def marks(events):
    return [e[4:] for e in events if e.startswith("700-")]


if SOURCE:
    store_path = re.compile(rb"/nix/store/[0-9a-df-np-sv-z]{32}-")
    named = []
    for folder, _dirs, files in os.walk(SOURCE):
        for f in files:
            path = os.path.join(folder, f)
            if not os.path.islink(path):
                with open(path, "rb") as fh:
                    if store_path.search(fh.read()):
                        named.append(os.path.relpath(path, SOURCE))
    check("its download names no Nix store path", not named, str(named))

confs = sorted(f[:-5] for f in os.listdir(CONFS) if f.endswith(".conf"))
check("sixteen releases, each a module", len(confs) == 16, str(confs))


def release(name):
    module = Module(os.path.join(CONFS, name + ".conf"))
    try:
        module.send("INIT")         # what the server always says first
        hello = module.until("299 ", 30)
        check(f"{name}: loads", bool(hello) and hello[-1] == "299 OK LOADED SUCCESSFULLY",
              str(hello[-3:]))
        module.send("AUDIO")
        module.until("207 ", 10)
        module.send("audio_output_method=server", ".")
        check(f"{name}: sends its sound to the server",
              (module.until("203 ", 10) or [""])[-1] == "203 OK AUDIO INITIALIZED")
        module.send("LIST VOICES")
        voices = [v[4:] for v in module.until("200 OK VOICE LIST SENT", 10)
                  if v.startswith("200-")]
        language = LANGUAGE.get(name, "en-US")
        check(f"{name}: its nine voices, in {language}",
              [v.split("\t")[:2] for v in voices] == [[v, language] for v in VOICES], str(voices))
        sentence = SENTENCE[language[:2]]
        events, samples, rate, _stop = module.speak(sentence)
        seconds = len(samples) / rate if rate else 0
        check(f"{name}: says the sentence to its end",
              events[:2] == ["200 OK SPEAKING", "701 BEGIN"] and events[-1] == "702 END",
              str(events[-4:]))
        check(f"{name}: real sound, as long as a sentence ({seconds:.1f} s)",
              1.0 < seconds < 20, f"rate {rate}, {len(samples)} samples")
        check(f"{name}: not silence (loudness {loudness(samples):.0f})",
              loudness(samples) > 300)

        events, samples, rate, _stop = module.speak(as_orca(sentence))
        with_marks = len(samples) / rate if rate else 0
        check(f"{name}: Orca's text, with a mark before every word, takes no longer",
              abs(with_marks - seconds) < 0.25, f"{with_marks:.1f} s, {seconds:.1f} s without")
        check(f"{name}: and says when it is at which word",
              marks(events) == re.findall('name="(.*?)"', as_orca(sentence)), str(marks(events)))
        events, samples, rate, _stop = module.speak("Hello")
        check(f"{name}: no long silence behind a word",
              events[-1:] == ["702 END"] and silence_behind(samples, rate) < 0.4,
              f"{silence_behind(samples, rate):.2f} s")

        for voice in VOICES:
            module.choose(voice)
            events, samples, rate, _stop = module.speak(sentence)
            check(f"{name}: {voice} speaks, and doesn't squeal or break",
                  loudness(samples) > 300 and shrillness(samples) < 1.9
                  and not overloaded(samples),
                  f"loudness {loudness(samples):.0f}, shrillness {shrillness(samples):.1f}, "
                  f"{overloaded(samples)} samples at the limit")
    finally:
        module.quit()


def stops_and_pauses(name):
    module = Module(os.path.join(CONFS, name + ".conf"))
    try:
        module.send("INIT")
        module.until("299 ", 30)
        module.send("AUDIO")
        module.until("207 ", 10)
        module.send("audio_output_method=server", ".")
        module.until("203 ", 10)
        events, samples, rate, stopped_in = module.speak(
            "This is a long sentence that goes on and on, so that there is time to "
            "stop it in the middle, as a screen reader does when a key is pressed. " * 3,
            stop_after_first=True)
        check(f"{name}: a stop is answered at once ({stopped_in})",
              stopped_in is not None and stopped_in < 1.0, str(events[-3:]))
        events, samples, rate, _stop = module.speak("And it speaks again after a stop.")
        check(f"{name}: and it speaks again after a stop",
              events[-1:] == ["702 END"] and loudness(samples) > 300, str(events[-3:]))
        # The server puts marks of its own between the sentences. When it goes
        # on after a pause, it does so from the last one that it was told of.
        events, samples, rate, _stop = module.speak(
            'This is the first sentence. <mark name="__spd_0"/>This is the second one. '
            '<mark name="__spd_1"/>And this is the third, and the last one.',
            stop_after_first=True, ask="PAUSE")
        check(f"{name}: a pause comes at the end of a sentence, so that nothing is lost",
              events[-1:] == ["704 PAUSE"] and marks(events) in (["__spd_0"], ["__spd_0", "__spd_1"]),
              str(events[-4:]))
    finally:
        module.quit()


# Each release has a processor of its own. How soon a stop is answered is
# measured afterwards, when nothing else is running.
with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 1) as pool:
    list(pool.map(release, confs))
if "dtpc1-46-us" in confs:
    stops_and_pauses("dtpc1-46-us")

print(f"{passed[0]} passed, {len(failures)} failed"
      + (": " + "; ".join(failures) if failures else ""))
sys.exit(1 if failures else 0)
