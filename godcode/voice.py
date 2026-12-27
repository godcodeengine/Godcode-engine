"""Voice: speak a scroll into being, and hear its answer.

The road from mouth to machine has four steps, and a person stands on it:

1. **Hear.** A recording becomes words (ElevenLabs Scribe), with the
   language's own keywords offered as key terms so they are heard well.
2. **Shape.** Words become a scroll by the fixed rules in
   :func:`shape_scroll`. No model guesses here: the same words always
   shape the same scroll, so anyone can check the work.
3. **Read back.** The scroll is parsed, linted, and explained in plain
   words, so a misheard word is met before it can act.
4. **Consent.** Only a person's yes (or an explicit ``--run``) runs it,
   and always under the strict sandbox.

Permissions can never be granted by voice. A scroll that needs a file or
the network has that line written by hand, where it can be read twice.

Only the standard library is used. Shaping works offline; hearing and
speaking need ``ELEVENLABS_API_KEY`` in the environment.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .errors import GodCodeError
from .lexer import KEYWORDS
from .tongues import _CODE_ALIASES, resolve

API_ROOT = "https://api.elevenlabs.io/v1"
HEAR_MODEL = "scribe_v2"
SPEAK_MODEL = "eleven_v4"
#: The most characters one answer may spend when spoken aloud.
SPEAK_LIMIT = 2000
AUDIO_LIMIT = 25 * 1024 * 1024

#: Language hints, sent only where ElevenLabs lists the language. As of
#: December 2026 its hearing lists neither Setswana nor Nigerian Pidgin,
#: and its speaking lists Setswana but not Igbo.
HEAR_LANGUAGE = {"en": "en", "zu": "zu", "ig": "ig"}
SPEAK_LANGUAGE = {"en": "en", "tn": "tn", "zu": "zu"}


class VoiceError(GodCodeError):
    """The spoken words could not be heard, shaped, or answered."""

    def __init__(self, msg: str, hint: str | None = None):
        super().__init__(f"{msg} {hint}" if hint else msg)
        self.hint = hint


# ---------------------------------------------------------------------------
# Shaping: words -> scroll
# ---------------------------------------------------------------------------
_UNITS = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve "
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: n * 10 for n, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_SCALES = {"thousand": 1000, "million": 1000000}

# Spoken phrase -> written mark. Longest phrase is tried first.
_PHRASES = {
    "is greater than or equal to": ">=", "is less than or equal to": "<=",
    "greater than or equal to": ">=", "less than or equal to": "<=",
    "is at least": ">=", "is at most": "<=",
    "is greater than": ">", "is more than": ">", "is less than": "<",
    "greater than": ">", "more than": ">", "less than": "<",
    "is equal to": "IS", "equals": "IS",
    "plus": "+", "minus": "-", "times": "*", "multiplied by": "*",
    "divided by": "/", "modulo": "%",
    "open bracket": "(", "close bracket": ")",
    "open list": "[", "close list": "]", "comma": ",",
    "new line": "\n", "next line": "\n",
}
_PHRASE_KEYS = sorted(((tuple(p.split()), m) for p, m in _PHRASES.items()),
                      key=lambda pair: -len(pair[0]))

_CURLY = str.maketrans({"“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
                        "’": "'", "‘": "'"})
_SPOKEN_QUOTE = re.compile(
    r"\b(?:open\s+)?quote\b[\s,:.]*(.*?)[\s,]*\b(?:unquote|(?:end|close)\s+quote)\b",
    re.IGNORECASE | re.DOTALL)

# Statements that begin a line of their own.
_HEADS = {"DECLARE", "REVEAL", "INVOKE", "SEAL", "TESTIFY", "DEFINE", "RETURN",
          "REQUIRE", "ENSURE", "NEVER", "IF", "FOR", "WHILE", "TRY", "CATCH",
          "BREAK", "CONTINUE", "BEGIN", "END", "ENDIF", "ENDFOR", "ENDWHILE",
          "ENDTRY", "ELSE", "ASCEND", "IMPORT", "RESHAPE"}
_CLOSABLE = {"IF": "ENDIF", "FOR": "ENDFOR", "WHILE": "ENDWHILE", "TRY": "ENDTRY"}
_OPENERS = {"IF", "FOR", "WHILE", "TRY", "DEFINE", "BEGIN"}
_CLOSERS = {"ENDIF", "ENDFOR", "ENDWHILE", "ENDTRY", "END"}


def _plain(word: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", word)
                   if not unicodedata.combining(ch))


def _pieces(text: str) -> list[tuple[str, str]]:
    """Split a transcript into ('text'|'num'|'word'|'mark'|'pause'|'stop', value)."""
    # Words said between quotes are kept exactly; everything else is code.
    kept: list[str] = []

    def keep(match) -> str:
        kept.append(match.group(1))
        return f" \x00{len(kept) - 1}\x00 "

    text = unicodedata.normalize("NFC", text.replace("\x00", "")).translate(_CURLY)
    text = re.sub(r'"([^"]*)"', keep, text)
    text = _SPOKEN_QUOTE.sub(keep, text)
    if '"' in text or re.search(r"\b(?:un)?quote\b", text, re.IGNORECASE):
        raise VoiceError(
            "A quote was opened and never closed, or closed and never opened.",
            hint='Say "quote", then the words, then "unquote".')
    out: list[tuple[str, str]] = []
    depth = 0
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\x00":
            j = text.index("\x00", i + 1)
            out.append(("text", kept[int(text[i + 1:j])]))
            i = j + 1
        elif c.isdigit():
            # "1,000" is one number, except in a list, where commas divide.
            rule = r"\d+(?:\.\d+)?" if depth else r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
            m = re.compile(rule).match(text, i)
            if m is None:
                raise VoiceError(f"The number near {text[i:i + 8]!r} could not be read.")
            out.append(("num", m.group().replace(",", "")))
            i = m.end()
        elif c.isalpha() or c == "_":
            m = re.compile(r"[^\W\d][\w']*").match(text, i)
            out.append(("word", m.group().replace("'", "")))
            i = m.end()
        elif c in "([":
            depth += 1
            out.append(("mark", c))
            i += 1
        elif c in ")]":
            depth = max(0, depth - 1)
            out.append(("mark", c))
            i += 1
        elif text[i:i + 2] in ("<=", ">=", "!=", "=="):
            out.append(("mark", text[i:i + 2]))
            i += 2
        elif c in "+*/%<>=":
            out.append(("mark", c))
            i += 1
        elif c == "-":
            joined = 0 < i < len(text) - 1 and text[i - 1].isalpha() and text[i + 1].isalpha()
            if not joined:  # "twenty-five" is one number, "a - b" is a sum
                out.append(("mark", "-"))
            i += 1
        elif c == ",":
            out.append(("pause", ","))
            i += 1
        elif c in ".;?!\n":
            out.append(("stop", ""))
            i += 1
        else:
            i += 1
    return out


def _phrases(pieces):
    """Turn spoken operators ("is greater than") into their marks."""
    out = []
    i = 0
    while i < len(pieces):
        for words, mark in _PHRASE_KEYS:
            span = pieces[i:i + len(words)]
            if len(span) == len(words) and all(
                    k == "word" and v.lower() == w for (k, v), w in zip(span, words)):
                if mark == "\n":
                    out.append(("stop", ""))
                else:
                    out.append(("word" if mark == "IS" else "mark", mark))
                i += len(words)
                break
        else:
            out.append(pieces[i])
            i += 1
    return _pauses(out)


def _pauses(pieces):
    """A comma is a pause in speech, but a divider inside brackets."""
    out, depth = [], 0
    for kind, value in pieces:
        if kind == "mark" and value in ("(", "["):
            depth += 1
        elif kind == "mark" and value in (")", "]"):
            depth = max(0, depth - 1)
        if kind != "pause":
            out.append((kind, value))
        elif depth:
            out.append(("mark", ","))
    return out


def _numbers(pieces):
    """Turn English number words into digits: "one hundred and five" -> 105."""
    def word(at):
        return pieces[at][1].lower() if at < len(pieces) and pieces[at][0] == "word" else ""

    out = []
    i = 0
    while i < len(pieces):
        if word(i) not in _UNITS and word(i) not in _TENS:
            out.append(pieces[i])
            i += 1
            continue
        total = group = 0
        last = ""  # what kind of number word came before
        while True:
            w = word(i)
            if w in _UNITS and (last in ("", "scale") or (last == "tens" and 0 < _UNITS[w] < 10)):
                group += _UNITS[w]
                last = "unit"
            elif w in _TENS and last in ("", "scale"):
                group += _TENS[w]
                last = "tens"
            elif w == "hundred" and last == "unit" and 0 < group < 10:
                group *= 100
                last = "scale"
            elif w in _SCALES and last and group:
                total += group * _SCALES[w]
                group = 0
                last = "scale"
            elif w == "and" and last == "scale" and (word(i + 1) in _UNITS or word(i + 1) in _TENS):
                pass
            else:
                break
            i += 1
        value = str(total + group)
        if word(i) == "point" and word(i + 1) in _UNITS and _UNITS[word(i + 1)] < 10:
            i += 1
            value += "."
            while word(i) in _UNITS and _UNITS[word(i)] < 10:
                value += str(_UNITS[word(i)])
                i += 1
        out.append(("num", value))
    return out


def _keywords(pieces, table):
    """Mark keywords: yields (kind, written, canonical) triples."""
    def alias(word):
        upper = word.upper()
        if upper in KEYWORDS:
            return upper
        return table["aliases"].get(upper) or table["aliases"].get(_plain(upper))

    out = []
    i = 0
    while i < len(pieces):
        kind, value = pieces[i]
        nxt = pieces[i + 1] if i + 1 < len(pieces) else ("", "")
        if kind != "word":
            out.append((kind, value, None))
            i += 1
            continue
        if nxt[0] == "word":
            pair = (value.upper(), nxt[1].upper())
            canon = table["compounds"].get(pair) or table["compounds"].get(
                (_plain(pair[0]), _plain(pair[1])))
            if canon:
                out.append(("key", " ".join(pair), canon))
                i += 2
                continue
            if alias(value) == "END" and alias(nxt[1]) in _CLOSABLE:
                canon = _CLOSABLE[alias(nxt[1])]
                out.append(("key", canon, canon))
                i += 2
                continue
        canon = alias(value)
        if canon is None and value.lower() == "reshape":
            canon = "RESHAPE"
        out.append(("key", value.upper(), canon) if canon else ("name", value.lower(), None))
        i += 1
    return out


def _lines(tokens):
    """Break the stream into statements, one to a line."""
    lines, line = [], []

    def turn():
        nonlocal line
        if line:
            lines.append(line)
        line = []

    for tok in tokens:
        kind, _, canon = tok
        if kind == "stop":
            turn()
            continue
        before = line[-1][2] if line else None
        if kind == "key" and canon in _HEADS:
            if not (canon == "IF" and before == "ELSE"):
                turn()
        elif before in ("ELSE", "TRY", "CATCH"):
            turn()
        line.append(tok)
        if canon in ("THEN", "DO"):
            turn()
    turn()
    return lines


def _write(tok) -> str:
    kind, value, _ = tok
    if kind == "text":
        return '"' + value.strip().replace("\\", "\\\\").replace("\n", " ") + '"'
    return value


def _join(tokens) -> str:
    """Write tokens out, joining side-by-side names: daily total -> daily_total."""
    out = ""
    before = None
    for tok in tokens:
        word = _write(tok)
        if tok[0] == "name" and before is not None and before[0] == "name":
            out += "_" + word
        elif word in (")", "]", ",") or not out or out[-1] in "([":
            out += word
        elif word == "(" and before[0] == "name":
            out += word
        else:
            out += " " + word
        before = tok
    return out


def _call(tokens) -> str:
    """`greet with name and age` -> `greet(name, age)`."""
    if any(t[1] == "(" for t in tokens):
        return _join(tokens)
    for at, tok in enumerate(tokens):
        if tok[0] == "name" and tok[1] == "with":
            args, part = [], []
            for t in tokens[at + 1:] + [("key", "AND", "AND")]:
                if t[2] == "AND" or t[1] == ",":
                    if part:
                        args.append(_join(part))
                    part = []
                else:
                    part.append(t)
            return f"{_join(tokens[:at])}({', '.join(args)})"
    return _join(tokens) + "()"


def _statement(line) -> str:
    head = line[0][2]
    rest = line[1:]
    if head == "REVEAL" and rest:
        wrapped = rest[0][1] == "(" and rest[-1][1] == ")"
        return f"{line[0][1]}{_join(rest)}" if wrapped else f"{line[0][1]}({_join(rest)})"
    if head == "DECLARE" and rest and rest[0][0] == "name":
        if rest[0][1] in ("permission", "permissions"):
            raise VoiceError(
                "A permission cannot be granted by voice.",
                hint="Write the DECLARE PERMISSION line by hand, where it can be read twice.")
        if rest[0][1] == "intent" and len(rest) > 2 and rest[1][0] == "text":
            if rest[2][1] == "on":
                return (f"{line[0][1]} INTENT {_write(rest[1])} ON {_join(rest[3:])}")
    if head == "INVOKE" and rest:
        return f"{line[0][1]} {_call(rest)}"
    if head == "DEFINE" and rest and rest[0][2] == "RITE":
        return f"{line[0][1]} {rest[0][1]} {_call(rest[1:])}"
    if head == "FOR" and rest and rest[0][1] == "each":
        return f"{line[0][1]} {_join(rest[1:])}"
    return _join(line)


def shape_scroll(words: str, tongue: str = "en") -> str:
    """Shape spoken words into a scroll, by fixed rules and no guessing.

    The same words always give the same scroll. The result is not
    promised to be valid; check it before trusting it.
    """
    tongue = _CODE_ALIASES.get(tongue, tongue)
    table = resolve(tongue)
    lines = _lines(_keywords(_numbers(_phrases(_pieces(words))), table))
    if not lines:
        raise VoiceError("No words were heard, so there is no scroll to shape.")
    if not any(l[0][2] == "BEGIN" for l in lines):
        lines = [[("key", "BEGIN", "BEGIN"), ("key", "CREATION", "CREATION")], *lines]
        if not any(l[0][2] == "END" and len(l) > 1 and l[1][2] == "CREATION" for l in lines):
            lines.append([("key", "END", "END"), ("key", "CREATION", "CREATION")])
    out = [] if tongue == "en" else [f"# tongue: {tongue}"]
    depth = 0
    for line in lines:
        head = line[0][2]
        if head in _CLOSERS:
            depth = max(0, depth - 1)
        lift = 1 if head in ("ELSE", "CATCH") else 0
        out.append("  " * max(0, depth - lift) + _statement(line))
        if head in _OPENERS:
            depth += 1
    return "\n".join(out) + "\n"


def key_terms(tongue: str = "en") -> list[str]:
    """The words the ear should listen for: this tongue's keywords."""
    table = resolve(tongue)
    terms = [w.lower() for w in table["aliases"]]
    terms += [" ".join(pair).lower() for pair in table["compounds"]]
    terms += [w.lower() for w in KEYWORDS] + ["end if", "end for", "end while",
                                              "reshape", "quote", "unquote"]
    # Past 100 terms ElevenLabs bills every request as at least 20 seconds.
    return list(dict.fromkeys(terms))[:100]


# ---------------------------------------------------------------------------
# The ear and the mouth: ElevenLabs
# ---------------------------------------------------------------------------
def _ask(path: str, body: bytes, content_type: str) -> bytes:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise VoiceError(
            "There is no ElevenLabs key in this environment.",
            hint="Set ELEVENLABS_API_KEY, or pass the words yourself with --words.")
    request = urllib.request.Request(
        API_ROOT + path, data=body, method="POST",
        headers={"xi-api-key": key, "Content-Type": content_type})
    try:
        with urllib.request.urlopen(request, timeout=120) as reply:
            return reply.read()
    except urllib.error.HTTPError as err:
        detail = err.read(400).decode("utf-8", "replace")
        raise VoiceError(f"ElevenLabs refused the request ({err.code}): {detail}") from None
    except (urllib.error.URLError, TimeoutError) as err:
        raise VoiceError(f"ElevenLabs could not be reached: {err}") from None


def hear(audio: Path, tongue: str = "en", *, hear_as: str | None = None,
         model: str = HEAR_MODEL) -> str:
    """Turn a recording into words. The recording is sent to ElevenLabs."""
    tongue = _CODE_ALIASES.get(tongue, tongue)
    terms = key_terms(tongue)
    try:
        data = audio.read_bytes()
    except OSError as err:
        raise VoiceError(f"The recording could not be read: {err}") from None
    if len(data) > AUDIO_LIMIT:
        raise VoiceError("The recording is larger than 25 MB. Speak a shorter scroll.")
    fields = [("model_id", model), ("tag_audio_events", "false"),
              *(("keyterms", term) for term in terms)]
    language = hear_as or HEAR_LANGUAGE.get(tongue)
    if language:
        fields.append(("language_code", language))
    edge = uuid.uuid4().hex
    body = b"".join(
        f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
        .encode("utf-8") for name, value in fields)
    body += (f'--{edge}\r\nContent-Disposition: form-data; name="file"; '
             f'filename="scroll{audio.suffix}"\r\n'
             "Content-Type: application/octet-stream\r\n\r\n").encode("utf-8")
    body += data + f"\r\n--{edge}--\r\n".encode("ascii")
    reply = _ask("/speech-to-text", body, f"multipart/form-data; boundary={edge}")
    try:
        return str(json.loads(reply)["text"]).strip()
    except (ValueError, KeyError, TypeError):
        raise VoiceError("ElevenLabs answered, but without any words.") from None


def speak(text: str, tongue: str = "en", *, voice: str | None = None,
          model: str = SPEAK_MODEL) -> bytes:
    """Turn words into spoken MP3 audio."""
    tongue = _CODE_ALIASES.get(tongue, tongue)
    voice = voice or os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if not voice or not re.fullmatch(r"[A-Za-z0-9_-]+", voice):
        raise VoiceError("No voice was chosen to speak with.",
                         hint="Set ELEVENLABS_VOICE_ID, or pass --voice.")
    if len(text) > SPEAK_LIMIT:
        raise VoiceError(f"The answer is longer than {SPEAK_LIMIT} characters, "
                         "so it was not spoken and no credits were spent.")
    payload = {"text": text, "model_id": model}
    if tongue in SPEAK_LANGUAGE:
        payload["language_code"] = SPEAK_LANGUAGE[tongue]
    return _ask(f"/text-to-speech/{voice}", json.dumps(payload).encode("utf-8"),
                "application/json")


# ---------------------------------------------------------------------------
# `godcode speak`
# ---------------------------------------------------------------------------
_NOTICE = re.compile(r"🕊|\[[A-Z]+\]")


def spoken_lines(output: list[str]) -> list[str]:
    """The scroll's own words, without the engine's notices."""
    return [l for l in output if l.strip() and not _NOTICE.match(l)]


def cmd_speak(args) -> int:
    from godcode.explain import explain_facts, human_summary
    from godcode.webrun import check_creation, run_creation

    say = (lambda *a: None) if args.json else print
    report = {"tool": "godcode", "command": "speak", "ok": False, "tongue": args.tongue,
              "heard": None, "source": None, "check": None, "run": None, "error": None}

    def finish(code: int) -> int:
        report["ok"] = code == 0
        if args.json:
            print(json.dumps(report, ensure_ascii=False))
        return code

    try:
        if bool(args.audio) == bool(args.words):
            print("godcode: give a recording or --words, one of the two", file=sys.stderr)
            return 2
        heard = args.words or hear(Path(args.audio), args.tongue,
                                   hear_as=args.hear_as, model=args.hear_model)
        report["heard"] = heard
        say(f"Heard:\n  {heard}\n")
        source = shape_scroll(heard, args.tongue)
        report["source"] = source
        say(f"Shaped:\n{source}")
        if args.out:
            Path(args.out).write_text(source, encoding="utf-8")
        check = report["check"] = check_creation(source)
        for found in check["diagnostics"]:
            say(f"  {found['severity']} {found['code']} (line {found['line']}): {found['message']}")
        if not check["ok"]:
            say("The scroll cannot be read yet, so nothing was run. Say it again, or mend it by hand.")
            return finish(1)
        # A name bound nowhere is the usual mark of a misheard word.
        if any(d["code"] == "GC002" for d in check["diagnostics"]):
            say("A name here was never declared. It may have been misheard, so nothing was run.")
            return finish(1)
        say(human_summary("you spoke", explain_facts(source, Path.cwd())))
        run = args.run
        if not run and not args.json and sys.stdin.isatty():
            run = input("\nShall it run? [y/N] ").strip().lower() in ("y", "yes")
        if not run:
            say("\nNothing was run.")
            return finish(0)
        result = report["run"] = run_creation(source)
        say()
        for line in result["output"]:
            say(line)
        if not result["ok"]:
            say(result["error"]["message"])
            return finish(1)
        words = "\n".join(spoken_lines(result["output"]))
        if args.say and words:
            Path(args.say).write_bytes(speak(words, args.tongue, voice=args.voice))
            say(f"\nThe answer is spoken in {args.say}")
        return finish(0)
    except (GodCodeError, OSError) as err:
        report["error"] = str(err)
        if not args.json:
            print(f"godcode: {err}", file=sys.stderr)
        return finish(1)


__all__ = ["VoiceError", "cmd_speak", "hear", "key_terms", "shape_scroll", "speak"]
