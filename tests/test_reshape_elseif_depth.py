"""RESHAPE reshaping, ELSE IF ladders, and the gentle rite-depth limit."""

import pytest

from godcode.cli import CanonicalFormatter
from godcode.errors import GodRuntimeError, ParseError, RiteDepthError, SandboxViolation
from godcode.errors import format_call_trace
from godcode.interpreter import Interpreter
from godcode.linter import lint_source
from godcode.sandbox import run_sandboxed
from godcode.tongues import parse_source


def run(src: str) -> list[str]:
    interp = Interpreter()
    interp.run_source(src)
    return [line for line in interp.output]


def wrap(body: str) -> str:
    return f"BEGIN CREATION\n{body}\nEND CREATION\n"


# -------------------------------------------------------------- RESHAPE

class TestReshape:
    def test_accumulates_inside_for(self):
        src = wrap(
            "DECLARE s AS 0\n"
            "FOR x IN [1, 2, 3, 4]\n"
            "  RESHAPE s AS s + x\n"
            "ENDFOR\n"
            "REVEAL(s)"
        )
        assert run(src) == ["10"]

    def test_reaches_the_scope_that_holds_the_name(self):
        src = wrap(
            "DECLARE count AS 0\n"
            "DEFINE RITE bump()\n"
            "  RESHAPE count AS count + 1\n"
            "END RITE\n"
            "INVOKE bump()\n"
            "INVOKE bump()\n"
            "REVEAL(count)"
        )
        assert run(src) == ["2"]

    def test_unknown_name_is_a_gentle_error_with_its_line(self):
        with pytest.raises(GodRuntimeError) as exc:
            run(wrap("RESHAPE ghost AS 1"))
        assert "ghost" in str(exc.value)
        assert exc.value.line == 2

    def test_reshape_is_a_soft_word(self):
        # A vessel may still be named `reshape`.
        assert run(wrap("DECLARE reshape AS 5\nREVEAL(reshape)")) == ["5"]

    def test_lint_flags_unknown_and_does_not_warn_shadowing(self):
        findings = lint_source(wrap(
            "DECLARE s AS 0\n"
            "FOR x IN [1]\n"
            "  RESHAPE s AS s + x\n"
            "ENDFOR\n"
            "REVEAL(s)\n"
            "RESHAPE ghost AS 1"
        ))
        rules = sorted(f.rule for f in findings)
        assert rules == ["GC002"]

    def test_formatter_round_trip(self):
        src = wrap("DECLARE s AS 0\nRESHAPE s AS s + 1\nREVEAL(s)")
        text = CanonicalFormatter().format(parse_source(src))
        assert "RESHAPE s AS s + 1" in text
        assert run(text) == ["1"]


# -------------------------------------------------------------- ELSE IF

GRADE = wrap(
    "DEFINE RITE grade(n)\n"
    "  IF n >= 80 THEN\n"
    "    RETURN \"distinction\"\n"
    "  ELSE IF n >= 60 THEN\n"
    "    RETURN \"merit\"\n"
    "  ELSE IF n >= 50 THEN\n"
    "    RETURN \"pass\"\n"
    "  ELSE\n"
    "    RETURN \"try again\"\n"
    "  ENDIF\n"
    "END RITE\n"
    "FOR n IN [90, 70, 55, 10]\n"
    "  REVEAL(grade(n))\n"
    "ENDFOR"
)


class TestElseIf:
    def test_ladder_picks_the_first_true_branch(self):
        assert run(GRADE) == ["distinction", "merit", "pass", "try again"]

    def test_ladder_without_final_else(self):
        src = wrap(
            "DECLARE n AS 5\n"
            "IF n > 10 THEN\n"
            "  REVEAL(\"big\")\n"
            "ELSE IF n > 1 THEN\n"
            "  REVEAL(\"middle\")\n"
            "ENDIF"
        )
        assert run(src) == ["middle"]

    def test_inline_chain(self):
        src = wrap('IF 1 > 2 THEN REVEAL("a") ELSE IF 2 > 1 THEN REVEAL("b")')
        assert run(src) == ["b"]

    def test_chained_branch_written_inline_closes_with_endif(self):
        src = wrap(
            "IF 1 > 2 THEN\n"
            "  REVEAL(\"a\")\n"
            "ELSE IF 2 > 1 THEN REVEAL(\"b\")\n"
            "ENDIF"
        )
        assert run(src) == ["b"]

    def test_ladder_needs_its_endif(self):
        with pytest.raises(ParseError):
            parse_source(wrap(
                "IF 1 > 2 THEN\n  REVEAL(1)\nELSE IF 2 > 1 THEN\n  REVEAL(2)"
            ))

    def test_formatter_keeps_the_ladder_flat(self):
        text = CanonicalFormatter().format(parse_source(GRADE))
        assert text.count("ELSE IF") == 2
        assert text.count("ENDIF") == 1
        assert run(text) == ["distinction", "merit", "pass", "try again"]


# ---------------------------------------------------------- rite depth

DOWN = wrap(
    "DEFINE RITE down(n)\n"
    "  IF n IS 0 THEN\n"
    "    RETURN 0\n"
    "  ENDIF\n"
    "  RETURN 1 + down(n - 1)\n"
    "END RITE\n"
    "REVEAL(down(DEPTH))"
)

ENDLESS = wrap(
    "DEFINE RITE f(n)\n"
    "  RETURN f(n + 1)\n"
    "END RITE\n"
    "REVEAL(f(0))"
)


class TestRiteDepth:
    def test_deep_but_finite_recursion_runs(self):
        # The host's default recursion limit used to stop this near 90.
        assert run(DOWN.replace("DEPTH", "500")) == ["500"]

    def test_endless_recursion_is_a_gentle_error(self):
        with pytest.raises(RiteDepthError) as exc:
            run(ENDLESS)
        assert "without returning" in str(exc.value)
        assert exc.value.line == 3

    def test_recursion_limit_is_restored_after_the_run(self):
        import sys
        before = sys.getrecursionlimit()
        with pytest.raises(RiteDepthError):
            run(ENDLESS)
        assert sys.getrecursionlimit() == before

    def test_sandbox_still_reports_its_budget(self):
        with pytest.raises(SandboxViolation):
            run_sandboxed(ENDLESS)

    def test_repeated_trace_lines_are_collapsed(self):
        trace = [{"rite": "f", "line": 3}] * 10
        lines = format_call_trace(trace)
        assert lines.count("Called by f at line 3") == 3
        assert "  ... the same call, 7 more times" in lines
        assert lines[-1] == "(most recent call last)"
