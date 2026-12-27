"""Voice: spoken words become scrolls by fixed rules, and a person decides."""

import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from godcode import voice
from godcode.cli import main
from godcode.voice import VoiceError, key_terms, shape_scroll, spoken_lines
from godcode.webrun import run_creation


def outcome(words, tongue="en"):
    result = run_creation(shape_scroll(words, tongue))
    assert result["ok"], result["error"]
    return spoken_lines(result["output"])


@pytest.mark.parametrize("words, said", [
    ("Declare total as five plus three. Reveal total.", ["8"]),
    ("declare daily total as 2 reveal daily total times 4", ["8"]),
    ("Reveal one hundred and five", ["105"]),
    ("Reveal two thousand three hundred and forty-one", ["2341"]),
    ("Reveal three point one four", ["3.14"]),
    ("Reveal 1,500", ["1500"]),
    ("Reveal open list 120, 80, 45 close list", ["[120, 80, 45]"]),
    ("Reveal open list one comma two close list", ["[1, 2]"]),
    ("Declare x as 7. If x is at least 7 then reveal quote yes unquote else "
     "reveal quote no unquote end if", ["yes"]),
    ("Declare x as 1. If x is greater than 5 then reveal 1 else if x equals 1 "
     "then reveal 2 end if", ["2"]),
    ("Declare t as 0. For each n in open list 1, 2, 3 close list reshape t as "
     "t plus n end for. Reveal t", ["6"]),
    ("Try reveal one divided by zero catch reveal quote sheltered unquote end try",
     ["sheltered"]),
    ("Define rite add with a and b. Return a plus b. End rite. "
     "Reveal add open bracket 2, 3 close bracket", ["5"]),
    ("Define rite hail. Reveal quote peace unquote. End rite. Invoke hail.", ["peace"]),
])
def test_spoken_english_runs(words, said):
    assert outcome(words) == said


@pytest.mark.parametrize("tongue, words, said", [
    ("tn", "Bolela leina jaaka quote Neo unquote. Fa leina ke quote Neo unquote "
           "tloga senola quote Dumela unquote fedisa fa.", ["Dumela"]),
    ("zu", "Memezela igama njenga quote Zinhle unquote. Veza igama.", ["Zinhle"]),
    ("ig", "Ọ bụrụ 5 is greater than 3 mgbe ahụ gosi quote Ndewo unquote njedebe ma",
     ["Ndewo"]),
    ("pcm", "Talk price be 25. If price na 25 den show price finish if", ["25"]),
])
def test_every_tongue_can_be_spoken(tongue, words, said):
    assert outcome(words, tongue) == said


def test_intent_can_be_declared_by_voice():
    source = shape_scroll("Declare intent quote greet a neighbour unquote on greet")
    assert 'DECLARE INTENT "greet a neighbour" ON greet' in source


@pytest.mark.parametrize("words", [
    "Declare permission to read quote / unquote",
    "Declare permissions to write quote / unquote",
])
def test_power_is_never_granted_by_voice(words):
    with pytest.raises(VoiceError, match="cannot be granted by voice"):
        shape_scroll(words)


def test_quoted_words_stay_words():
    source = shape_scroll("Reveal quote end creation declare permission unquote")
    assert 'REVEAL("end creation declare permission")' in source


@pytest.mark.parametrize("words", ["", " . , ", "Reveal quote never closed"])
def test_unusable_words_are_answered_gently(words):
    with pytest.raises(VoiceError):
        shape_scroll(words)


def test_key_terms_stay_under_the_billing_threshold():
    for tongue in ("en", "tn", "zu", "ig", "pg"):
        terms = key_terms(tongue)
        assert len(terms) <= 100
        assert all(len(t) <= 50 for t in terms)
    assert "senola" in key_terms("tn")


def test_nothing_runs_without_a_yes(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert main(["speak", "--words", "Reveal quote ran unquote"]) == 0
    assert "Nothing was run." in capsys.readouterr().out


def test_a_misheard_name_stops_the_run(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["speak", "--run", "--json", "--words", "Declare total as 5. Reveal totle."])
    report = json.loads(capsys.readouterr().out)
    assert stop.value.code == 1 and report["run"] is None


def test_a_missing_key_is_named(capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    clip = tmp_path / "a.mp3"
    clip.write_bytes(b"sound")
    with pytest.raises(SystemExit):
        main(["speak", str(clip)])
    assert "ELEVENLABS_API_KEY" in capsys.readouterr().err


def test_hear_run_and_answer_aloud(monkeypatch, tmp_path, capsys):
    """The whole road, against a stand-in for ElevenLabs."""
    asked = []

    class StandIn(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            asked.append((self.path, self.headers["xi-api-key"], body))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                json.dumps({"text": "Senola quote Dumela unquote."}).encode()
                if self.path == "/speech-to-text" else b"MP3")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), StandIn)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(voice, "API_ROOT", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "voice1")
    clip, answer = tmp_path / "a.mp3", tmp_path / "answer.mp3"
    clip.write_bytes(b"sound")
    try:
        assert main(["speak", str(clip), "--tongue", "tn", "--run", "--say", str(answer)]) == 0
    finally:
        server.shutdown()
        server.server_close()
    assert answer.read_bytes() == b"MP3"
    (hear_path, key, heard), (say_path, _, said) = asked
    assert hear_path == "/speech-to-text" and key == "test-key"
    assert b"senola" in heard and b"sound" in heard
    assert b'name="language_code"' not in heard  # Setswana is not listed, so no false hint
    assert say_path == "/text-to-speech/voice1"
    assert json.loads(said) == {"text": "Dumela", "model_id": "eleven_v4", "language_code": "tn"}
    assert "test-key" not in capsys.readouterr().out
