"""SpiritEngine -- discerns the spiritual intent behind words. 🕊

Loads the God Code training dataset, builds a keyword index over each row's
primary_action + spiritual_intent + logic_flows, and classifies new text by
keyword overlap. When nothing resonates, it falls back to silent contemplation.

This is a word-based hint, not verification. Sharing a word with a theme
does not prove a rite lives by it; only its contract clauses, weighed at
the thresholds, can keep or break a declared intent. Every report of a
match says so plainly, with its confidence, and says "not enough to judge"
when the evidence is too thin.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

_WORD_RE = re.compile(r"[a-z0-9]+")

# A double-quoted string literal, with backslash escapes honoured, so the
# words a rite merely speaks are never counted as words it lives by.
_LITERAL_RE = re.compile(r'"(?:\\.|[^"\\])*"')

# Below this confidence the word match says nothing worth reporting: one
# shared word is not enough to judge. The hint then says so plainly.
WORD_HINT_THRESHOLD = 0.25

STOPWORDS = frozenset(
    """
    a an the of and to in for on with by or is are was were be been being
    this that these those it its as at from into over under between through
    during before after above below up down out off again further then once
    here there when where why how all any both each few more most other some
    such no nor not only own same so than too very can will just don should
    now your you we they them their our us my me him her his she he i
    do does did have has had shall may might must would could ought
    """.split()
)

SILENT_CONTEMPLATION = {
    "intent": "Silent contemplation",
    "confidence": 0.0,
    "spiritual_intent": "The Spirit is quiet on this matter.",
    "suggestion": "BREATHE and try again.",
    "keywords": [],
}


def _keywords(text: str) -> set[str]:
    """Lowercase word tokens with stopwords removed."""
    return {w for w in _WORD_RE.findall((text or "").lower()) if w not in STOPWORDS}


def strip_string_literals(text: str) -> str:
    """Remove double-quoted string literals from *text*.

    A rite that merely prints a word gives no evidence about what it
    does, so the words inside its strings are taken out before any
    matching. The code around them, names, calls, and keywords, stays.
    """
    return _LITERAL_RE.sub("", text or "")


class SpiritEngine:
    """Keyword-overlap classifier over the God Code training dataset."""

    def __init__(self, dataset_path: str | Path | None = None) -> None:
        if dataset_path is None:
            # Default: god_code_training_dataset.csv at the repo root.
            dataset_path = Path(__file__).resolve().parent.parent / "god_code_training_dataset.csv"
        self.dataset_path = Path(dataset_path)
        self.rows: list[dict] = self._load()
        # v4.0 -- declared intents: rite name -> natural-language intent text,
        # registered by DECLARE INTENT and consulted by resolve_intent().
        self.declared_intents: dict[str, str] = {}

    def _load(self) -> list[dict]:
        try:
            with open(self.dataset_path, newline="", encoding="utf-8") as f:
                records = list(csv.reader(f))
        except OSError:
            # No dataset beside the engine (e.g. an installed copy):
            # the Spirit is quiet, and classify() falls back gracefully.
            return []
        if not records:
            return []
        header, records = records[0], records[1:]
        rows: list[dict] = []
        buf: list[str] = []
        for rec in records:
            if len(rec) == len(header):
                # A row ends here: the code field may have spanned earlier
                # physical lines (unquoted), accumulated in buf.
                code = "\n".join(buf + [rec[0]])
                row = dict(zip(header, [code] + rec[1:]))
                row["keywords"] = _keywords(
                    " ".join(row[c] for c in ("primary_action", "spiritual_intent", "logic_flows"))
                )
                rows.append(row)
                buf = []
            else:
                # Continuation line of the multi-line code field.
                buf.extend(rec)
        return rows

    def classify(self, text: str) -> dict:
        """Classify text -> {intent, confidence, spiritual_intent, suggestion, keywords}.

        The result is a word-based hint, not verification: it names the
        dataset theme whose words the text shares most, with the share as
        its confidence. A single shared word can name a theme, so a low
        confidence means the hint says little. See word_hint().
        """
        words = _keywords(text)
        best: dict | None = None
        best_overlap = 0
        best_confidence = 0.0
        for row in self.rows:
            overlap = len(words & row["keywords"])
            if overlap == 0:
                continue
            confidence = overlap / max(1, len(row["keywords"]))
            # Most shared keywords wins; ties go to the row whose
            # vocabulary best explains the input (highest confidence),
            # so an incidental word cannot outshout the true theme.
            if overlap > best_overlap or (
                overlap == best_overlap and confidence > best_confidence
            ):
                best, best_overlap, best_confidence = row, overlap, confidence
        if best is None:
            return dict(SILENT_CONTEMPLATION)
        confidence = min(1.0, best_overlap / max(1, len(best["keywords"])))
        return {
            "intent": best["primary_action"],
            "confidence": round(confidence, 4),
            "spiritual_intent": best["spiritual_intent"],
            "suggestion": best["next_suggestions"],
            "keywords": sorted(words & best["keywords"]),
        }

    def prophesy(self, program_text: str) -> str:
        """Compose a 2-3 sentence divine forecast over a program's lines."""
        lines = [ln.strip() for ln in (program_text or "").splitlines() if ln.strip()]
        results = [self.classify(ln) for ln in lines] or [dict(SILENT_CONTEMPLATION)]
        counts = Counter(r["intent"] for r in results)
        top = max(counts.values())
        # Dominant intent = mode; ties resolve to the earliest line's intent.
        dominant = next(r for r in results if counts[r["intent"]] == top)
        avg_conf = sum(r["confidence"] for r in results) / len(results)
        pct = round(avg_conf * 100)
        return (
            f"Thus the Spirit speaks over this creation: the prevailing wind is "
            f"'{dominant['intent']}', discerned with a {pct}% word match. "
            f"{dominant['spiritual_intent']} "
            f"Therefore the counsel of heaven is this: {dominant['suggestion']}"
        )

    # ------------------------------------------------- v4.0: intent layer

    def declare_intent(self, rite_name: str, text: str) -> None:
        """Register a natural-language intent on a named rite."""
        self.declared_intents[str(rite_name)] = str(text)

    def word_hint(self, declared: str, discerned: dict) -> dict:
        """Report the word match between a declared intent and a discerned one.

        *declared* is the natural-language text from DECLARE INTENT;
        *discerned* is a classify() result for the rite's actual words
        (with string literals already stripped, so words merely printed
        do not count). Returns ``{verdict, confidence, shared_keywords}``:

        - ``"match"``: the discerned theme is confident enough to judge
          and shares words with the declared intent.
        - ``"no match"``: the theme is confident enough to judge and
          shares no words with the declared intent.
        - ``"not enough to judge"``: the discerned confidence sits below
          WORD_HINT_THRESHOLD, so the words say too little either way.

        A "match" is a hint, not proof. Only contract clauses keep or
        break a declared intent.
        """
        declared_words = _keywords(declared)
        # Only the words the rite itself contributed count as shared:
        # discerned["keywords"] holds the body's words that matched the
        # theme. The theme's own name and description are labels, not
        # evidence, so they never appear here.
        shared = sorted(
            declared_words & {str(k).lower() for k in (discerned.get("keywords") or [])}
        )
        confidence = float(discerned.get("confidence") or 0.0)
        if confidence < WORD_HINT_THRESHOLD:
            verdict = "not enough to judge"
        elif shared:
            verdict = "match"
        else:
            verdict = "no match"
        return {
            "verdict": verdict,
            "confidence": round(confidence, 4),
            "shared_keywords": shared,
        }

    def intents_aligned(self, declared: str, discerned: dict) -> bool:
        """Deprecated: kept for one release. Use word_hint() instead.

        True only when the word hint is a "match": the discerned theme
        is confident enough to judge and shares a word with the declared
        intent. A single shared word, or a word merely printed inside a
        string, no longer counts as alignment.
        """
        return self.word_hint(declared, discerned)["verdict"] == "match"

    def resolve_intent(self, text: str) -> dict:
        """Classify *text* and report which declared intents its words hint at.

        Returns the classify() payload plus ``aligned_with``: a list of
        ``{rite, declared, shared_keywords}`` for every declared intent
        sharing at least one keyword with the text. The name
        ``aligned_with`` is kept for one release; read it as a word hint,
        not as proof of alignment. Each entry also carries the hint
        ``verdict`` ("match", "no match", or "not enough to judge") and
        its ``confidence``, so callers can tell a thin hint from a
        sturdy one.
        """
        result = self.classify(text)
        words = _keywords(text)
        aligned_with = []
        for rite, declared in self.declared_intents.items():
            shared = sorted(words & _keywords(declared))
            if shared:
                hint = self.word_hint(declared, result)
                aligned_with.append(
                    {"rite": rite, "declared": declared,
                     "shared_keywords": shared,
                     "verdict": hint["verdict"],
                     "confidence": hint["confidence"]}
                )
        result["aligned_with"] = aligned_with
        return result

    def counsel(self, question: str) -> str:
        """Speak 2-3 sentences of counsel over a question, in prophesy's voice."""
        r = self.classify(question)
        pct = round(r["confidence"] * 100)
        return (
            f"Concerning '{question}', the Spirit discerns '{r['intent']}' "
            f"with a {pct}% word match. {r['spiritual_intent']} "
            f"Therefore the counsel of heaven is this: {r['suggestion']}"
        )
