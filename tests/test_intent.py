"""Tests for God Code v4.0 -- the intent layer (DECLARE INTENT, resolve_intent)."""

import json

import pytest

from godcode import cli
from godcode.ast import Declare, DeclareIntent
from godcode.errors import ParseError
from godcode.interpreter import Interpreter
from godcode.lexer import Lexer
from godcode.parser import Parser
from godcode.spirit import SpiritEngine


def _parse(src):
    return Parser(Lexer(src).lex()).parse()


def _creation(src):
    program = _parse(src)
    return program.statements[0].statements


def _interp():
    return Interpreter(spirit=SpiritEngine(), log_path=None)


ALIGNED_SCROLL = """\
BEGIN CREATION
  DECLARE INTENT "bring peace to the household" ON evening_blessing
  DEFINE RITE evening_blessing()
    REVEAL("peace upon this house")
  END RITE
  INVOKE evening_blessing()
END CREATION
"""

DRIFT_SCROLL = """\
BEGIN CREATION
  DECLARE INTENT "bring peace to the household" ON war_drum
  DEFINE RITE war_drum()
    DECLARE contract AS 1
    DECLARE manifest AS 2
    DECLARE tally AS 1 + 2
    REVEAL(tally)
  END RITE
  INVOKE war_drum()
END CREATION
"""
# The contract and manifest names are there on purpose: they make the
# rite's words discern confidently as a different theme ("Deploy smart
# contract"), so the hint is a genuine "no match", not a thin one.


# ------------------------------------------------------------------ parsing


class TestDeclareIntentParsing:
    def test_declare_intent_parses(self):
        (stmt,) = _creation('BEGIN CREATION\n  DECLARE INTENT "bring peace" ON rite1\nEND CREATION\n')
        assert isinstance(stmt, DeclareIntent)
        assert stmt.text == "bring peace"
        assert stmt.rite == "rite1"

    def test_keywords_are_case_insensitive(self):
        (stmt,) = _creation('BEGIN CREATION\n  declare intent "bring peace" on rite1\nEND CREATION\n')
        assert isinstance(stmt, DeclareIntent)
        assert stmt.text == "bring peace"

    def test_plain_declare_named_intent_still_works(self):
        # `DECLARE intent AS x` must not take the intent path.
        (stmt,) = _creation("BEGIN CREATION\n  DECLARE intent AS 5\nEND CREATION\n")
        assert isinstance(stmt, Declare)
        assert stmt.name == "intent"

    def test_missing_on_is_a_parse_error(self):
        with pytest.raises(ParseError):
            _parse('BEGIN CREATION\n  DECLARE INTENT "bring peace" rite1\nEND CREATION\n')

    def test_missing_quotes_is_a_parse_error(self):
        with pytest.raises(ParseError):
            _parse("BEGIN CREATION\n  DECLARE INTENT peace ON rite1\nEND CREATION\n")


# ------------------------------------------------------------------ spirit


class TestResolveIntent:
    def test_resolve_intent_keys(self):
        result = SpiritEngine().resolve_intent("bring peace to the household")
        assert set(result) == {"intent", "confidence", "spiritual_intent",
                               "suggestion", "keywords", "aligned_with"}
        assert result["intent"] == "Blessing of peace"
        assert result["aligned_with"] == []

    def test_aligned_with_names_declared_intents(self):
        spirit = SpiritEngine()
        spirit.declare_intent("evening_blessing", "bring peace to the household")
        spirit.declare_intent("war_drum", "count the harvest tally")
        result = spirit.resolve_intent("peace for the whole household tonight")
        assert len(result["aligned_with"]) == 1
        entry = result["aligned_with"][0]
        assert entry["rite"] == "evening_blessing"
        assert entry["declared"] == "bring peace to the household"
        assert "peace" in entry["shared_keywords"]

    def test_intents_aligned_needs_more_than_one_word(self):
        spirit = SpiritEngine()
        # One shared word at 9% is not enough to judge: the old blessing
        # of a single word is exactly the over-promise this change mends.
        thin = spirit.classify("peace upon this house")
        assert spirit.intents_aligned("bring peace to the household", thin) is False
        assert spirit.word_hint("bring peace to the household", thin)["verdict"] == \
            "not enough to judge"
        # Three shared words at 27% is a match.
        sturdy = spirit.classify(
            "DECLARE peace AS 1\nDECLARE household AS 2\nDECLARE bring AS 3")
        assert spirit.intents_aligned("bring peace to the household", sturdy) is True
        # A confidently different theme is no match, not a thin hint.
        drifted = spirit.classify("xqzwk blarg zzzfnord tally seven")
        assert spirit.intents_aligned("bring peace to the household", drifted) is False
        assert spirit.word_hint("bring peace to the household", drifted)["verdict"] == \
            "not enough to judge"

    def test_tie_break_prefers_the_true_theme(self):
        # "reveal" also appears in an unrelated row; the peace row must win
        # the tie because its vocabulary explains more of the input.
        result = SpiritEngine().classify('REVEAL("peace upon this house")')
        assert result["intent"] == "Blessing of peace"


# ------------------------------------------------------------------ runtime


class TestDeclareIntentRuntime:
    def test_printing_the_word_is_not_enough_to_judge(self, capsys):
        # The rite only prints the word "peace". Once its string literal
        # is stripped, nothing is left but the bare REVEAL(), so the
        # engine says "not enough to judge" instead of blessing the match.
        interp = _interp()
        interp.run_source(ALIGNED_SCROLL)
        out = capsys.readouterr().out
        assert "[INTENT] evening_blessing: not enough to judge" in out
        assert "[WARNING]" not in out
        (check,) = interp.intent_checks
        assert check["rite"] == "evening_blessing"
        assert check["declared"] == "bring peace to the household"
        assert check["discerned"] == "Controlled data access"
        assert check["confidence"] == 0.0833
        assert check["status"] == "unverified"
        assert check["hint"] == {"verdict": "not enough to judge",
                                 "confidence": 0.0833,
                                 "shared_keywords": []}
        # Deprecated, kept for one release: false while unverified.
        assert check["aligned"] is False

    def test_drift_warns_but_never_fails_the_run(self, capsys):
        interp = _interp()
        interp.run_source(DRIFT_SCROLL)  # must not raise
        out = capsys.readouterr().out
        assert "[WARNING] war_drum drifts from its declared intent" in out
        assert "The Spirit counsels; it does not condemn." in out
        assert "3" in interp.output  # the rite still ran to completion
        (check,) = interp.intent_checks
        assert check["rite"] == "war_drum"
        assert check["status"] == "unverified"
        assert check["hint"]["verdict"] == "no match"
        assert check["aligned"] is False

    def test_intent_without_spirit_is_silent(self, capsys):
        interp = Interpreter(log_path=None)  # no spirit bound
        interp.run_source(ALIGNED_SCROLL)
        assert interp.intent_checks == []
        assert "[WARNING]" not in capsys.readouterr().out

    def test_intent_demo_example_runs_clean_in_sandbox(self):
        import os

        from godcode.sandbox import run_sandboxed_with_interpreter

        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        source = open(os.path.join(repo, "examples", "intent_demo.god"),
                      encoding="utf-8").read()
        output, interp = run_sandboxed_with_interpreter(source)
        assert output  # REVEAL lines captured
        assert len(interp.intent_checks) == 2
        # Neither rite carries clauses, so both stand unverified: the
        # first only prints the word "peace", the second drifts.
        assert interp.intent_checks[0]["status"] == "unverified"
        assert interp.intent_checks[0]["hint"]["verdict"] == "not enough to judge"
        assert interp.intent_checks[0]["aligned"] is False
        assert interp.intent_checks[1]["status"] == "unverified"
        assert interp.intent_checks[1]["hint"]["verdict"] == "no match"
        assert interp.intent_checks[1]["aligned"] is False


# ------------------------------------------------------------------ CLI


class TestIntentCLI:
    def test_intent_human_output(self, capsys):
        rc = cli.main(["intent", "bring peace to the household"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "[INTENT]" in out
        assert "Blessing of peace" in out
        assert "word match" in out

    def test_intent_json(self, capsys):
        try:
            rc = cli.main(["intent", "--json", "bring peace to the household"])
        except SystemExit as exc:
            rc = exc.code
        assert rc == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["command"] == "intent"
        assert payload["result"]["intent"] == "Blessing of peace"
        # aligned_with is kept for one release, as the word hint it is.
        assert payload["result"]["aligned_with"] == []

    def test_run_json_carries_intents_array(self, tmp_path, capsys):
        scroll = tmp_path / "aligned.god"
        scroll.write_text(ALIGNED_SCROLL, encoding="utf-8")
        try:
            rc = cli.main(["run", "--json", str(scroll)])
        except SystemExit as exc:
            rc = exc.code
        assert rc == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True
        (entry,) = payload["intents"]
        assert entry["rite"] == "evening_blessing"
        assert entry["discerned"] == "Controlled data access"
        assert entry["status"] == "unverified"
        assert entry["hint"]["verdict"] == "not enough to judge"
        assert entry["hint"]["confidence"] == 0.0833
        assert entry["hint"]["shared_keywords"] == []
        # Deprecated, kept for one release.
        assert entry["aligned"] is False

    def test_run_sandbox_json_carries_intents_array(self, tmp_path, capsys):
        scroll = tmp_path / "drift.god"
        scroll.write_text(DRIFT_SCROLL, encoding="utf-8")
        try:
            rc = cli.main(["run", "--sandbox", "--json", str(scroll)])
        except SystemExit as exc:
            rc = exc.code
        assert rc == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True
        (entry,) = payload["intents"]
        assert entry["status"] == "unverified"
        assert entry["hint"]["verdict"] == "no match"
        assert entry["aligned"] is False

    def test_fmt_round_trip(self, tmp_path, capsys):
        scroll = tmp_path / "intent.god"
        scroll.write_text(ALIGNED_SCROLL, encoding="utf-8")
        rc = cli.main(["fmt", str(scroll)])
        assert rc == 0
        out = capsys.readouterr().out
        assert 'DECLARE INTENT "bring peace to the household" ON evening_blessing' in out
        # The canonical form parses back to the same statement.
        stmts = _creation(out)
        stmt = stmts[0]
        assert isinstance(stmt, DeclareIntent)
        assert stmt.text == "bring peace to the household"
        assert stmt.rite == "evening_blessing"


# ------------------------------------------------------- honest reporting


class TestHonestIntentReporting:
    def test_word_hint_verdicts(self):
        spirit = SpiritEngine()
        # A confident theme that shares words: a match, with its confidence.
        match = spirit.classify(
            "DECLARE peace AS 1\nDECLARE household AS 2\nDECLARE bring AS 3")
        hint = spirit.word_hint("bring peace to the household", match)
        assert hint == {"verdict": "match", "confidence": 0.2727,
                        "shared_keywords": ["bring", "household", "peace"]}
        # A confident theme that shares nothing: no match.
        other = spirit.classify(
            "DECLARE contract AS 1\nDECLARE manifest AS 2")
        hint = spirit.word_hint("bring peace to the household", other)
        assert hint["verdict"] == "no match"
        assert hint["confidence"] == 0.25
        assert hint["shared_keywords"] == []
        # A thin theme: not enough to judge, however many words it shares.
        thin = spirit.classify("peace upon this house")
        hint = spirit.word_hint("bring peace to the household", thin)
        assert hint["verdict"] == "not enough to judge"
        assert hint["confidence"] == 0.0909
        # Silence: nothing to judge at all.
        silent = spirit.classify("xqzwk blarg zzzfnord")
        hint = spirit.word_hint("bring peace to the household", silent)
        assert hint == {"verdict": "not enough to judge", "confidence": 0.0,
                        "shared_keywords": []}

    def test_string_literals_are_stripped_before_matching(self):
        from godcode.spirit import strip_string_literals

        assert strip_string_literals('REVEAL("peace upon {name}")') == "REVEAL()"
        assert strip_string_literals('REVEAL("a \\"quoted\\" word")') == "REVEAL()"
        assert strip_string_literals("DECLARE x AS 5") == "DECLARE x AS 5"

    def test_status_kept_when_clauses_hold(self, capsys):
        # The checkable half: clauses that all hold keep the intent.
        src = """\
BEGIN CREATION
  DECLARE INTENT "bring peace to the household" ON evening_blessing
  DEFINE RITE evening_blessing()
    REQUIRE 1 IS 1
    REVEAL("peace upon this house")
  END RITE
  INVOKE evening_blessing()
END CREATION
"""
        interp = _interp()
        interp.run_source(src)
        (check,) = interp.intent_checks
        assert check["status"] == "kept"
        assert check["aligned"] is True
        assert check["hint"]["verdict"] == "not enough to judge"

    def test_run_json_validates_against_the_new_schema(self, tmp_path, capsys):
        import jsonschema

        scroll = tmp_path / "aligned.god"
        scroll.write_text(ALIGNED_SCROLL, encoding="utf-8")
        try:
            rc = cli.main(["run", "--json", str(scroll)])
        except SystemExit as exc:
            rc = exc.code
        assert rc == 0
        payload = json.loads(capsys.readouterr().out)
        from godcode.tools import read_schema

        text, error = read_schema("run")
        assert error is None
        schema = json.loads(text)
        assert schema["$id"] == "https://getgodcode.com/schemas/2026-12/run.json"
        jsonschema.Draft202012Validator(schema).validate(payload)
