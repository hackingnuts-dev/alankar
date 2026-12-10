"""The speech and language pillar: hearing (whisper.cpp and Whisper), translating (Opus-MT), reading aloud (Windows'
voices) and understanding simple commands. Nothing here turns the microphone on: what is heard is speech a Windows
voice made, written to WAV files in each test's own folder (deleted with it). Nothing is read aloud through the
speakers unless ALANKAR_TEST_ALOUD=1.

On Linux the voice is eSpeak NG's, and the sound server (PulseAudio, PipeWire or WSLg) is given a sink that goes
nowhere and a made-up microphone (a 440 hertz tone) for this file's tests (PULSE_SINK and PULSE_SOURCE), taken away
after: nothing is played through the real speakers, and the real microphone is never turned on."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from alankar.compiler import analyse, build

HINDI_HELLO = "नमस्ते"
LINUX = sys.platform.startswith("linux")
on_linux_only = pytest.mark.skipif(not LINUX, reason="Linux's own voices and sound server")


def needs_a_voice():
    """On Linux the English voice is eSpeak NG's, which a desktop has and a minimal server doesn't."""
    if LINUX and shutil.which("espeak-ng") is None:
        pytest.skip("eSpeak NG isn't installed here (a desktop has it; sudo apt install espeak-ng)")


def sound_library_here() -> bool:
    """Is the sound server's library (libpulse, which a desktop has) here for programs to load?"""
    from alankar.tools.doctor import _loadable
    return not LINUX or (_loadable("pulse") and _loadable("pulse_simple"))


def needs_the_sound_library():
    if not sound_library_here():
        pytest.skip("the sound server's library (libpulse0) isn't here: a desktop has it, a minimal server doesn't "
                    "(test_a_missing_sound_library_is_named checks what a program says then)")


def needs_speech():
    from alankar.tools.install import speech_installed
    if not speech_installed():
        pytest.skip("whisper.cpp, Whisper and Opus-MT aren't installed (alankar install speech)")


def hindi_voice(env=None) -> bool:
    if LINUX:
        found = subprocess.run(["espeak-ng", "--voices=hi"], capture_output=True, text=True, timeout=30,
                               env={**os.environ, **(env or {})}) if shutil.which("espeak-ng") else None
        return bool(found) and any(len(line.split()) >= 5 and not line.split()[4].startswith("mb/")
                                   for line in found.stdout.splitlines()[1:])
    from alankar.tools.doctor import windows_voices
    return any(0x39 in languages for _, languages in windows_voices())


@pytest.fixture(scope="module", autouse=True)
def quiet_sound_server():
    """(Linux) A sink that goes nowhere and a made-up microphone, for the programs this file runs: the names
    PULSE_SINK and PULSE_SOURCE are given, for those the sound server could make."""
    if not LINUX or shutil.which("pactl") is None:
        yield {}
        return
    made, loaded = {}, []
    for setting, module, name, more in (("PULSE_SINK", "module-null-sink", "sink_name", []),
                                        ("PULSE_SOURCE", "module-sine-source", "source_name", ["frequency=440"])):
        called = f"alankar_test_{setting[6:].lower()}_{os.getpid()}"
        done = subprocess.run(["pactl", "load-module", module, f"{name}={called}", *more], capture_output=True,
                              text=True, timeout=30)
        if done.returncode == 0:
            made[setting] = called
            loaded.append(done.stdout.strip())
    before = {setting: os.environ.get(setting) for setting in made}
    os.environ.update(made)
    yield made
    for setting, value in before.items():
        if value is None:
            os.environ.pop(setting, None)
        else:
            os.environ[setting] = value
    for module in loaded:
        subprocess.run(["pactl", "unload-module", module], capture_output=True, timeout=30)


@pytest.fixture
def without_hindi(tmp_path) -> dict:
    """(Linux) eSpeak NG's data with its Hindi voice left out (ESPEAK_DATA_PATH), so a program meets a computer
    that has no Hindi voice."""
    data = next((folder for folder in (Path("/usr/lib/x86_64-linux-gnu/espeak-ng-data"),
                                       Path("/usr/share/espeak-ng-data")) if (folder / "lang").is_dir()), None)
    if data is None:
        pytest.skip("eSpeak NG's data isn't where Ubuntu and Debian keep it")
    made = tmp_path / "espeak" / "espeak-ng-data"
    made.mkdir(parents=True)
    for entry in data.iterdir():
        if entry.name == "lang":
            shutil.copytree(entry, made / "lang", ignore=lambda folder, names: [n for n in names if n == "hi"])
        elif entry.name != "hi_dict":
            (made / entry.name).symlink_to(entry)
    env = {"ESPEAK_DATA_PATH": str(made.parent)}
    assert not hindi_voice(env), "eSpeak NG still found its Hindi voice"
    return env


def problem(source) -> str:
    analysis = analyse(source)
    assert analysis.problems, "expected a mistake"
    return str(analysis.problems[0])


def run(source, tmp_path, name="program", ok=True, testing=False, env=None) -> list[str]:
    program = tmp_path / f"{name}.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / f"{name}.exe", path=program, testing=testing).exe
    done = subprocess.run([str(exe)], capture_output=True, timeout=600, cwd=tmp_path, stdin=subprocess.DEVNULL,
                          env={**os.environ, **(env or {})})
    output = done.stdout.decode("utf-8").replace("\r\n", "\n")
    if ok:
        assert done.returncode == 0, output + done.stderr.decode("utf-8", "replace")
    else:
        assert done.returncode != 0, "expected the program to stop"
        output += done.stderr.decode("utf-8", "replace")
    return output.splitlines()


# --- what the checker says ----------------------------------------------------------------------------------------

def test_words_need_a_sound():
    said = problem('x is "hello"\nshow the words in x\n')
    assert "'the words in' needs a sound here, but 'x' is text" in said
    assert "a recording of 5 seconds from the microphone" in said


def test_other_languages_are_the_ais():
    said = problem('show "hello" translated into French\n')
    assert "into English or Hindi, not French" in said and "translated into French by the AI" in said


def test_commands_are_a_list_of_text():
    said = problem('show the command in "lights on" out of "lights on"\n')
    assert "needs a list of text" in said


def test_translating_text_needs_text():
    said = problem("show 5 translated into Hindi\n")
    assert "needs text here" in said


def test_reading_aloud_needs_nothing_installed(tmp_path):
    """A program that only reads aloud (or matches commands) is built without whisper.cpp or the translators."""
    needs_a_voice()
    source = 'clip is the speech of "Hello there."\nshow the command in "lights on please" out of a list of ' \
             '"lights on", "lights off"\nshow clip\'s length is more than 0.5\n'
    assert run(source, tmp_path) == ["lights on", "yes"]
    assert not (tmp_path / "whisper.dll").exists() and not (tmp_path / "speech-models").exists()
    assert not (tmp_path / "onnxruntime.dll").exists()
    assert not (tmp_path / "libwhisper.so.1").exists() and not (tmp_path / "libonnxruntime.so.1").exists()


# --- commands -----------------------------------------------------------------------------------------------------

def test_commands_allow_for_small_differences(tmp_path):
    source = '''commands is a list of "lights on", "lights off", "play music", "stop the music", "बत्ती जलाओ"
for each heard in a list of "Turn the lights on, please.", "lights of", "Please play some music!", "stop music now", "what time is it", "", "बत्ती जलाओ।", "LIGHTS OFF":
    show "[" joined with the command in heard out of commands joined with "]"
'''
    assert run(source, tmp_path) == ["[lights on]", "[lights off]", "[play music]", "[stop the music]", "[]", "[]",
                                     "[बत्ती जलाओ]", "[lights off]"]


def test_the_voices_on_this_computer(tmp_path):
    needs_a_voice()
    lines = run("for each voice in the voices on this computer:\n    show voice\n", tmp_path)
    assert any("English" in line for line in lines), lines


def test_hindi_aloud_without_a_hindi_voice_says_how_to_add_one(tmp_path, request):
    env = request.getfixturevalue("without_hindi") if LINUX else None  # (on Linux, eSpeak NG without its Hindi)
    if hindi_voice(env):
        pytest.skip("this computer has a Hindi voice")
    said = "\n".join(run(f'clip is the speech of "{HINDI_HELLO}"\n', tmp_path, ok=False, env=env))
    if LINUX:
        assert "no Hindi voice yet" in said and "sudo apt install espeak-ng" in said, said
        assert "English can be read aloud already." in said
    else:
        assert "no Hindi voice yet" in said and "'Add voices'" in said and "Hindi (India)" in said
    said = "\n".join(run('clip is the speech of "hello" in Hindi\n', tmp_path, name="named", ok=False, env=env))
    assert "no Hindi voice yet" in said
    if LINUX:  # (English still speaks)
        assert run('clip is the speech of "hello"\nshow clip\'s rate\n', tmp_path, name="english", env=env) == ["24000"]


def test_speech_is_a_sound_that_can_be_saved(tmp_path):
    needs_a_voice()
    source = '''save the speech of "This is a test of the speech pillar." to "spoken.wav"
clip is a sound from "spoken.wav"
show clip's rate
show clip's length is more than 1
'''
    assert run(source, tmp_path) == ["24000", "yes"]
    assert (tmp_path / "spoken.wav").stat().st_size > 48000


def test_playing_a_sound(tmp_path):
    """'play clip' with a sound is this pillar's (a quiet tenth of a second), not the games pillar's video."""
    needs_the_sound_library()
    assert run('clip is a silence for 0.1 seconds\nplay clip\nshow "played"\n', tmp_path) == ["played"]
    assert not (tmp_path / "raylib.dll").exists()


@pytest.mark.skipif(os.environ.get("ALANKAR_TEST_ALOUD") != "1", reason="reads aloud through the speakers")
def test_speaking_aloud(tmp_path):
    assert run('read "The speech pillar works." aloud\nshow "said"\n', tmp_path) == ["said"]


# --- the sound server and the microphone, on Linux ----------------------------------------------------------------

def _strongest(samples, rate) -> float:
    import numpy
    spectrum = numpy.abs(numpy.fft.rfft(samples * numpy.hanning(len(samples))))
    return float(numpy.argmax(spectrum) * rate / len(samples))


@on_linux_only
def test_playing_goes_through_the_sound_server(tmp_path, quiet_sound_server):
    """'play clip' plays through the sound server (here into a sink that goes nowhere, whose monitor parec records):
    the tone that comes out is the tone that was played, and the program waited until it had been."""
    import numpy
    if "PULSE_SINK" not in quiet_sound_server or shutil.which("parec") is None:
        pytest.skip("the sound server couldn't make a sink for the test (or parec isn't installed)")
    heard = tmp_path / "heard.raw"
    with open(heard, "wb") as out:
        listener = subprocess.Popen(["parec", f"--device={quiet_sound_server['PULSE_SINK']}.monitor", "--raw",
                                     "--format=s16le", "--rate=32000", "--channels=1"], stdout=out)
        try:
            for _ in range(200):  # (until parec is recording: the sink's monitor gives silence all the time)
                time.sleep(0.05)
                if heard.stat().st_size > 3200:
                    break
            began = time.monotonic()
            assert run('clip is a tone of 1000 hertz for 1 seconds\nplay clip\nshow "played"\n', tmp_path) == \
                ["played"]
            assert time.monotonic() - began > 1.0  # (it waited until the second had been played)
            time.sleep(0.3)
        finally:
            listener.terminate()
            listener.wait(timeout=10)
    samples = numpy.frombuffer(heard.read_bytes()[:(heard.stat().st_size // 2) * 2], dtype="<i2") / 32768.0
    loud = samples[numpy.abs(samples) > 0.05]
    assert len(loud) > 32000 * 0.8, len(loud)
    assert abs(_strongest(samples, 32000) - 1000) < 5


@on_linux_only
def test_the_microphone_on_linux(tmp_path, quiet_sound_server):
    """Recordings from the made-up microphone (a 440 hertz tone): one second, then half a second straight after,
    each at 32,000 samples a second, and the microphone's name as the sound server gives it."""
    if "PULSE_SOURCE" not in quiet_sound_server:
        pytest.skip("the sound server couldn't make a microphone for the test (module-sine-source)")
    lines = run("show the name of the microphone\nfirst is a recording of 1 second from the microphone\n"
                "second is a raw recording of 0.5 seconds from the microphone\nstop listening\n"
                "show first's length\nshow second's rate\nshow the strongest frequency of first\n"
                "show the strongest frequency of second\n", tmp_path)
    assert lines[0] and lines[1:3] == ["1", "32000"], lines
    assert abs(float(lines[3]) - 440) < 3 and abs(float(lines[4]) - 440) < 3, lines


@on_linux_only
def test_without_a_sound_server_it_says_so(tmp_path):
    """No sound server: the microphone's name is "", and recording and playing stop the program with a plain
    message."""
    if not sound_library_here():
        pytest.skip("the sound server's library isn't here: test_a_missing_sound_library_is_named")
    env = {"PULSE_SERVER": f"unix:{tmp_path / 'no-server-here'}"}
    assert run('show "[" joined with the name of the microphone joined with "]"\n', tmp_path, env=env) == ["[]"]
    said = "\n".join(run("clip is a recording of 1 second from the microphone\n", tmp_path, name="record", ok=False,
                         env=env))
    assert "The microphone couldn't be turned on" in said and "PipeWire or PulseAudio" in said, said
    said = "\n".join(run("clip is a tone of 440 hertz for 0.2 seconds\nplay clip\n", tmp_path, name="play", ok=False,
                         env=env))
    assert "couldn't play that sound" in said and "sound server" in said, said


# --- translating --------------------------------------------------------------------------------------------------

def test_translating_both_ways(tmp_path):
    needs_speech()
    source = '''show "The weather is very nice today." translated into Hindi
show "आप कैसे हैं?" translated into English
show "मुझे दूध खरीदने की याद दिलाना।" translated into English
show "" translated into Hindi
'''
    assert run(source, tmp_path) == ["मौसम आज बहुत अच्छा है.", "How are you?", "Remind me of buying milk.", ""]
    assert (tmp_path / "speech-models" / "english-hindi" / "LICENSE.txt").exists()
    assert "Apache" in (tmp_path / "speech-models" / "english-hindi" / "LICENSE.txt").read_text(encoding="utf-8")
    assert "Helsinki-NLP" in (tmp_path / "speech-models" / "NOTICE.txt").read_text(encoding="utf-8")


def test_several_sentences_are_translated_one_by_one(tmp_path):
    needs_speech()
    lines = run('show "Good morning. Where is the station?" translated into Hindi\n', tmp_path)
    assert len(lines) == 1 and lines[0].count("?") == 1 and "स्टेशन" in lines[0], lines


def test_translating_by_the_ai_while_testing(tmp_path):
    """'by the AI' asks the AI for the translation alone (here a pretend answer, as 'alankar test' allows)."""
    source = '''while testing, pretend the AI answers "Bonjour"
test that "Good morning" translated into French by the AI is "Bonjour"
'''
    lines = run(source, tmp_path, testing=True)
    assert lines[-1] == "1 test: 1 passed, 0 failed.", lines


# --- hearing ------------------------------------------------------------------------------------------------------

ROUND_TRIP = '''save the speech of "Please remind me to call the doctor tomorrow morning." to "said.wav"
clip is a sound from "said.wav"
show the English words in clip
show the words in clip
show the language spoken in clip
'''


def _check_heard(lines):
    for heard in lines[:2]:
        words = heard.lower()
        assert all(word in words for word in ("remind", "call", "doctor", "tomorrow", "morning")), lines
    assert lines[2] == "English"


def test_hearing_what_a_voice_said(tmp_path):
    needs_speech()
    lines = run(ROUND_TRIP, tmp_path)
    _check_heard(lines)
    for name in (("libwhisper.so.1", "libggml.so.1", "libggml-base.so.1", "libggml-cpu-x64.so") if LINUX else
                 ("whisper.dll", "ggml.dll", "ggml-base.dll", "ggml-cpu-x64.dll")):
        assert (tmp_path / name).exists(), name
    assert (tmp_path / "speech-models" / "whisper.bin").exists()
    assert "OpenAI" in (tmp_path / "speech-models" / "WHISPER-LICENSE.txt").read_text(encoding="utf-8")


def test_hearing_on_the_processor_hears_the_same(tmp_path):
    needs_speech()
    lines = run(ROUND_TRIP, tmp_path, env={"ALANKAR_SPEECH_DEVICE": "processor"})
    _check_heard(lines)


def test_silence_and_noise_are_heard_as_nothing(tmp_path):
    """Whisper makes up words ("Thank you.") for a recording with nobody speaking; a recording whose loudest tenth
    of a second is quieter than -50 decibels is nothing, as is one too short to hear, and Silero VAD leaves out loud
    noise and a steady tone, while quiet speech is heard."""
    needs_speech()
    source = '''show "[" joined with the words in a silence for 0.05 seconds joined with "]"
show "[" joined with the words in a silence for 3 seconds joined with "]"
show "[" joined with the words in a noise for 3 seconds at minus 60 decibels joined with "]"
show "[" joined with the words in a noise for 3 seconds at minus 20 decibels joined with "]"
show "[" joined with the words in a tone of 300 hertz for 3 seconds joined with "]"
save the speech of "Please remind me to call the doctor tomorrow morning." to "said.wav"
quiet is a sound from "said.wav" times 0.05
show the words in quiet
'''
    lines = run(source, tmp_path)
    assert lines[:5] == ["[]"] * 5, lines
    assert "doctor" in lines[5].lower(), lines


def test_hearing_hindi(tmp_path):
    needs_speech()
    if not hindi_voice():
        pytest.skip("hearing Hindi is tested with speech a Hindi Windows voice makes; this computer has none")
    source = '''save the speech of "मैं कल सुबह बाज़ार जाऊँगा।" to "hindi.wav"
clip is a sound from "hindi.wav"
show the language spoken in clip
show the Hindi words in clip
heard is the Hindi words in clip
show heard translated into English
'''
    lines = run(source, tmp_path)
    if LINUX:  # (eSpeak NG's Hindi is robotic: Whisper takes it for another language when it isn't told which, and
        #        mishears a word or two, so on Linux only hearing it as Hindi, and translating that, are checked)
        assert "कल" in lines[1] and "बाज" in lines[1], lines
        assert "tomorrow" in lines[2].lower(), lines
        return
    assert lines[0] == "Hindi"
    assert "कल" in lines[1] and "सुबह" in lines[1], lines
    assert "tomorrow" in lines[2].lower(), lines


def test_a_voice_note_heard_and_matched_to_a_command(tmp_path):
    needs_speech()
    source = '''save the speech of "Could you turn the kitchen lights off?" to "asked.wav"
heard is the English words in a sound from "asked.wav"
show the command in heard out of a list of "kitchen lights on", "kitchen lights off", "play music"
'''
    assert run(source, tmp_path) == ["kitchen lights off"]


# --- installing ---------------------------------------------------------------------------------------------------

def test_downloads_are_pinned():
    from alankar.tools.install import speech_downloads, speech_pinned
    full, small = speech_downloads(False), speech_downloads(True)
    for download in full + small:
        assert len(download.sha256) == 64 and download.size > 0
        assert "/resolve/main/" not in download.url  # (each at a pinned commit)
    assert any(d.name.endswith("ggml-large-v3-turbo-q5_0.bin") for d in full)
    assert any(d.name.endswith("ggml-small.bin") for d in small)
    assert any("quantized" in d.name for d in small) and not any("quantized" in d.name for d in full)
    pinned = speech_pinned()
    assert pinned["english-hindi"]["original"] == "Helsinki-NLP/opus-mt-en-hi"
    assert pinned["whisper_cpp"]["sha256"] == "b30a7eb598a85356d85ef31e1116b2dd22edeeb45393262cc2ee40ba64745011"


def test_the_small_models_say_their_hindi_is_weaker(monkeypatch, tmp_path):
    from alankar.tools import install
    monkeypatch.setenv("ALANKAR_HOME", str(tmp_path))
    said = []
    assert install.install_speech(say=lambda *a, **k: said.append(" ".join(map(str, a))), ask=lambda _: "no",
                                  small=True) == 1
    text = "\n".join(said)
    assert "weaker" in text and "Nothing was downloaded." in text
    assert not any(tmp_path.glob("cache/speech-*"))


@on_linux_only
@on_linux_only
def test_a_missing_sound_library_is_named(tmp_path):
    """Without the sound server's library (a minimal server), playing a sound says which library is missing, the
    package that brings it and the command; not at a terminal, nothing is asked and nothing installed."""
    if sound_library_here():
        pytest.skip("the sound server's library is here")
    said = "\n".join(run("clip is a tone of 440 hertz for 0.2 seconds\nplay clip\n", tmp_path, name="play", ok=False))
    assert "needs a library this computer doesn't have: libpulse" in said, said
    assert "libpulse0" in said and "Install it now?" not in said, said


@on_linux_only
def test_doctor_checks_the_voices_and_the_sound_server_on_linux():
    needs_a_voice()
    from alankar.tools.doctor import LINUX_SECTIONS, check_speech_linux
    assert check_speech_linux in [check for _, check in LINUX_SECTIONS]
    found = {finding.what: finding for finding in check_speech_linux()}
    assert found["Reading English aloud"].ok and "eSpeak NG" in found["Reading English aloud"].detail
    assert "Reading Hindi aloud" in found and "The desktop's speech service (speech-dispatcher)" in found
    assert "Playing sounds and the microphone" in found and "Hearing and translating speech" in found
    assert found["Programs that speak, play or record"].ok


@pytest.mark.windows_only("Windows' voices and the Vulkan SDK (on Linux: the test above)")
def test_doctor_checks_the_voices_and_the_vulkan_sdk():
    from alankar.tools.doctor import check_speech
    from alankar.tools.install import whisper_prebuilt
    found = {finding.what: finding for finding in check_speech()}
    assert "Reading English aloud" in found and "Reading Hindi aloud" in found
    # (a release's whisper.cpp came built for graphics cards: then the SDK, only for building it, isn't mentioned)
    assert ("The Vulkan SDK (to build speech for the graphics card)" in found) == (whisper_prebuilt() is None)
    if not hindi_voice():
        assert found["Reading Hindi aloud"].note and "Add voices" in found["Reading Hindi aloud"].detail


# --- the milestone: Voice Notes ------------------------------------------------------------------------------------

def test_voice_notes(tmp_path):
    """examples/voice_notes, given a recording a Windows voice made (never the microphone), and commands typed with
    small mistakes: it writes the note down, reads it back (silently here), translates it, plays it and deletes it."""
    needs_speech()
    run('save the speech of "Buy milk and bread on the way home." to "note.wav"\n', tmp_path, name="make")
    source = (Path(__file__).parents[1] / "examples" / "voice_notes" / "voice_notes.alk").read_text(encoding="utf-8")
    program = tmp_path / "voice_notes.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "voice_notes.exe", path=program).exe
    typed = "record a note\nreed my notes\ntranslate the last note\nplay the last recording\nsing a song\nquit\n"
    done = subprocess.run([str(exe), "note.wav"], input=typed.encode(), capture_output=True, timeout=600,
                          cwd=tmp_path, env={**os.environ, "ALANKAR_SPEECH_SILENT": "1"})
    out = done.stdout.decode("utf-8").replace("\r\n", "\n")
    assert done.returncode == 0, out + done.stderr.decode("utf-8", "replace")
    notes = (tmp_path / "voice notes" / "notes.txt").read_text(encoding="utf-8").lower()
    assert "milk" in notes and "bread" in notes and "home" in notes
    assert (tmp_path / "voice notes" / "note 1.wav").exists()
    assert "Note 1 (English): " in out and "1. " in out
    assert "दूध" in out  # (milk, in the Hindi translation)
    assert "Playing note 1..." in out and "Sorry, I didn't understand 'sing a song'" in out
    assert out.rstrip().endswith("Goodbye.")
    done = subprocess.run([str(exe), "note.wav"], input=b"delete my notes\nquit\n", capture_output=True,
                          timeout=600, cwd=tmp_path, env={**os.environ, "ALANKAR_SPEECH_SILENT": "1"})
    assert "All 1 notes were deleted." in done.stdout.decode("utf-8")
    assert not (tmp_path / "voice notes" / "note 1.wav").exists()


# --- English or Hindi, and Hindi in Devanagari ---------------------------------------------------------------------

ARABIC_SCRIPT = range(0x0600, 0x0700)
HINGLISH = "Mujhe kal subah bank ko phone karna hai, aur bazaar se doodh bhi lena hai."


def devanagari(text):
    return any(0x0900 <= ord(c) <= 0x097F for c in text)


def test_naming_the_language_to_hear(tmp_path):
    """'turned into Hindi text' hears in Hindi, written in Devanagari; 'into English text' in English; 'into text'
    whichever of the two it sounds more like."""
    needs_speech()
    source = f'''save the speech of "{HINGLISH}" to "said.wav"
clip is a sound from "said.wav"
show clip turned into Hindi text
show clip turned into English text
show clip turned into text
show the words in clip
'''
    hindi, english, either, words = run(source, tmp_path)
    assert devanagari(hindi) and not any(ord(c) in ARABIC_SCRIPT for c in hindi), hindi
    assert "bank" in english.lower() and not devanagari(english), english
    assert either == words


def test_urdu_is_heard_again_as_hindi(tmp_path):
    """Spoken Hindi and Urdu sound alike, and Whisper sometimes writes Urdu. Only English and Hindi are allowed, so
    words that come out in Urdu's script are heard again as Hindi. (ALANKAR_SPEECH_TEST_FIRST_LANGUAGE makes the
    first try Urdu, as if Whisper had guessed it; nothing else in a program can.)"""
    needs_speech()
    run(f'save the speech of "{HINGLISH}" to "said.wav"\n', tmp_path, name="make")
    lines = run('clip is a sound from "said.wav"\nshow clip turned into text\n', tmp_path,
                env={"ALANKAR_SPEECH_TEST_FIRST_LANGUAGE": "ur"})
    assert devanagari(lines[0]) and not any(ord(c) in ARABIC_SCRIPT for c in lines[0]), lines


def test_voice_notes_says_when_a_hindi_note_cant_be_read_aloud(tmp_path, request):
    """With no Hindi voice, Voice Notes says so in plain English, and how to add one, instead of staying silent; an
    English note is read aloud as before, and the program carries on. (On Linux, eSpeak NG without its Hindi.)"""
    needs_speech()
    env = request.getfixturevalue("without_hindi") if LINUX else {}
    if hindi_voice(env):
        pytest.skip("this computer has a Hindi voice")
    (tmp_path / "voice notes").mkdir()
    (tmp_path / "voice notes" / "notes.txt").write_text("Call the bank tomorrow.\nकल सुबह बैंक को फोन करना है\n",
                                                         encoding="utf-8")
    source = (Path(__file__).parents[1] / "examples" / "voice_notes" / "voice_notes.alk").read_text(encoding="utf-8")
    program = tmp_path / "voice_notes.alk"
    program.write_text(source, encoding="utf-8")
    exe = build(source, tmp_path / "voice_notes.exe", path=program).exe
    run('save the speech of "hello" to "unused.wav"\n', tmp_path, name="make")
    done = subprocess.run([str(exe), "unused.wav"], input=b"read my notes\nread the last note\nquit\n",
                          capture_output=True, timeout=600, cwd=tmp_path,
                          env={**os.environ, "ALANKAR_SPEECH_SILENT": "1", **env})
    out = done.stdout.decode("utf-8").replace("\r\n", "\n")
    assert done.returncode == 0, out + done.stderr.decode("utf-8", "replace")
    assert "1. Call the bank tomorrow." in out and "2. कल सुबह बैंक को फोन करना है" in out
    assert out.count("This note is in Hindi, but this computer has no Hindi voice yet") == 2
    if LINUX:
        assert "install eSpeak NG, which speaks Hindi: sudo apt install espeak-ng" in out.replace("\n ", " "), out
    else:
        assert "'Add voices', search for Hindi, tick 'Hindi (India)'" in out.replace("\n ", " ")
    assert out.rstrip().endswith("Goodbye.")
