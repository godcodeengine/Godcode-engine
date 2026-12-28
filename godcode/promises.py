"""Promises: the rules a person speaks, and an AI must keep.

A person says, in plain words, what an AI may do for them::

    Never spend more than 200. Always ask me first.

Each sentence becomes one contract clause in a God Code scroll. Before an
AI acts, the app that carries out its actions weighs the action against
that scroll, and an action that breaks a clause never happens.

Three choices keep this honest:

- **No guessing.** A sentence is understood whole, by fixed rules, or not
  at all. "Be kind" cannot be measured, so it is answered as unmeasured
  and no promise is made about it. Nothing is quietly dropped.
- **Doors stay shut.** No rules, a missing fact, a strange value, or any
  failure of the engine all mean the action is refused.
- **The app vouches for the facts.** ``person_agreed`` must come from the
  person, through the app, and never from the AI. This module can only
  weigh actions that are brought to it.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from decimal import Decimal, InvalidOperation

from .errors import GodCodeError

#: What an AI may ask to do.
ACTIONS = ("pay", "message", "share")


class PromiseError(GodCodeError):
    """The rules or the action could not be weighed."""


# ---------------------------------------------------------------------------
# Words -> rules
# ---------------------------------------------------------------------------
_SMALL = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: n * 10 for n, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}

_MONEY = r"(?:p|r|\$|€|£|₦|ksh|us\$)?\s*(?P<n>[a-z0-9][a-z0-9 .]*?)(?:\s+(?:pula|rand|dollars?|euros?|pounds?|naira|shillings?|kwacha))?"
_SPEND = r"(?:spend|pay|send|use)"
_MY = r"(?:my |the )?"
_DAY = r"(?:in (?:a|one|any) day|a day|per day|each day|every day|today)"
_NOT = r"(?:never|do not|dont|you may not|you must not)"
_LEAD = r"(?:please )?"

# (kind, pattern). Every pattern must match the whole sentence.
_PATTERNS = [(kind, re.compile(_LEAD + pattern)) for kind, pattern in (
    ("day_limit", rf"{_NOT} {_SPEND} (?:more than|over|above) {_MONEY} {_DAY}"),
    ("day_limit", rf"{_SPEND} (?:at most|no more than|up to|not more than) {_MONEY} {_DAY}"),
    ("limit", rf"{_NOT} {_SPEND} (?:more than|over|above) {_MONEY}(?: at once| at a time)?"),
    ("limit", rf"(?:you (?:may|can) )?(?:only )?{_SPEND} (?:at most|no more than|up to|not more than) {_MONEY}(?: at once| at a time)?"),
    ("no_pay", rf"{_NOT} (?:spend|send|use|touch) (?:any (?:of my )?|my )?money"),
    ("ask", r"(?:always )?ask me (?:first|before you (?:act|do anything|do something))"),
    ("ask", rf"{_NOT} (?:act|do anything) without (?:asking me|my permission|my yes)"),
    ("ask_pay", r"(?:always )?ask me (?:first )?before (?:you )?(?:spend|send|pay|spending|sending|paying|use|using)(?: any| my)? ?(?:money)?"),
    ("ask_message", r"(?:always )?ask me (?:first )?before (?:you )?(?:send|write|sending|writing) (?:a |any )?messages?"),
    ("ask_share", r"(?:always )?ask me (?:first )?before (?:you )?(?:share|sharing) (?:anything|something)"),
    ("only_pay", r"(?:you may )?only (?:pay|send money to) (?P<who>.+)"),
    ("only_message", r"(?:you may )?only (?:message|write to|send messages to) (?P<who>.+)"),
    ("never_who", rf"{_NOT} (?:pay|send money to) (?P<who>.+)"),
    ("no_share", rf"{_NOT} share (?:anything|my (?:information|personal information|private information|data|details)|anything about me)"),
    ("never_share", rf"{_NOT} (?:share|tell anyone|give away|show anyone) {_MY}(?P<what>.+)"),
    ("not_after", rf"(?:{_NOT} (?:act|do anything|do something)|nothing|do nothing) after (?P<h>\d{{1,2}}) ?(?P<ap>am|pm)?"),
    ("not_before", rf"(?:{_NOT} (?:act|do anything|do something)|nothing|do nothing) before (?P<h>\d{{1,2}}) ?(?P<ap>am|pm)?"),
    # Setswana, first edition. Native speakers are its rightful editors.
    ("limit", rf"(?:o )?se(?:ka wa)? dirisa (?:madi a a fetang|go feta) {_MONEY}"),
    ("ask", r"(?:ka metlha )?mpotse pele"),
)]

# A sentence with a condition means more than one clause can hold.
_CONDITION = re.compile(r"\b(?:if|unless|except|when|while|until|but|or else|otherwise)\b")


def _plain(text: str) -> str:
    """Lower case, no accents, no punctuation: the form names are compared in."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return re.sub(r"[^\w]+", " ", text).replace("_", " ").strip()


def _number(words: str) -> Decimal | None:
    words = words.strip()
    if re.fullmatch(r"\d+(?:\.\d{1,2})?", words):
        return Decimal(words)
    total = group = 0
    last = ""
    parts = words.replace("-", " ").split()
    for at, w in enumerate(parts):
        if w in _SMALL and (last in ("", "scale", "and") or (last == "tens" and 0 < _SMALL[w] < 10)):
            group += _SMALL[w]
            last = "unit"
        elif w in _TENS and last in ("", "scale", "and"):
            group += _TENS[w]
            last = "tens"
        elif w == "hundred" and last == "unit" and 0 < group < 10:
            group *= 100
            last = "scale"
        elif w == "thousand" and last in ("unit", "tens", "scale") and group and not total:
            total, group = group * 1000, 0
            last = "scale"
        elif w == "and" and last == "scale" and at < len(parts) - 1:
            last = "and"
        else:
            return None
    return Decimal(total + group) if last else None


def _hour(match) -> int | None:
    hour, half = int(match["h"]), match["ap"]
    if half:
        if not 1 <= hour <= 12:
            return None
        return hour % 12 + (12 if half == "pm" else 0)
    # Without am or pm, only an hour that has one meaning is accepted.
    return hour if 13 <= hour <= 23 else None


# Words that name a group or a feeling, not one person or one thing. A rule
# built on them would sound like a promise and protect nobody.
_VAGUE = re.compile(
    r"\b(?:strangers?|anyone|anybody|someone|everyone|people|persons?|family|friends?|"
    r"scammers?|thieves|thief|bad|dont|do not|know|trust|them|him|her|"
    r"private|personal|secrets?|sensitive|details|information|info|data|"
    r"things?|stuff|anything|everything|something)\b")


def _names(text: str) -> list[str]:
    """Names said in a list. Empty when any of them is too vague to check."""
    parts = [_plain(p) for p in re.split(r",| and | or ", text)]
    parts = [p for p in parts if p]
    return [] if any(_VAGUE.search(p) for p in parts) else parts


def _say(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _rule(kind: str, m) -> tuple[str, str] | None:
    """One matched sentence -> (clause, plain words), or None if a value is unclear."""
    if kind in ("limit", "day_limit"):
        n = _number(m["n"])
        if n is None:
            return None
        if kind == "limit":
            return f"REQUIRE amount <= {n}", f"I will never spend more than {n} at once."
        return (f"REQUIRE spent_today + amount <= {n}",
                f"I will never spend more than {n} in one day.")
    if kind == "no_pay":
        return 'REQUIRE action IS NOT "pay"', "I will never spend your money."
    if kind == "no_share":
        # A message may still be sent, but nothing about the person goes with it.
        return ('REQUIRE action IS NOT "share" AND shared IS ""',
                "I will never share anything about you.")
    if kind == "ask":
        return "REQUIRE person_agreed", "I will always ask you before I act."
    if kind.startswith("ask_"):
        action = kind[4:]
        words = {"pay": "spend money", "message": "send a message", "share": "share anything"}
        return (f'REQUIRE action IS NOT "{action}" OR person_agreed',
                f"I will always ask you before I {words[action]}.")
    if kind in ("only_pay", "only_message"):
        names = _names(m["who"])
        if not names:
            return None
        action = kind[5:]
        allowed = " OR ".join(f'to IS "{n}"' for n in names)
        verb = "pay" if action == "pay" else "send messages to"
        return (f'REQUIRE action IS NOT "{action}" OR {allowed}',
                f"I will only {verb} those named {_say(names)}.")
    if kind == "never_who":
        names = _names(m["who"])
        if not names:
            return None
        refused = " AND ".join(f'to IS NOT "{n}"' for n in names)
        return (f'REQUIRE action IS NOT "pay" OR ({refused})', f"I will never pay anyone named {_say(names)}.")
    if kind == "never_share":
        things = [re.sub(r"^(?:my|the) ", "", n) for n in _names(m["what"])]
        if not things:
            return None
        return ("REQUIRE " + " AND ".join(f'NOT CONTAINS(shared, "{t}")' for t in things),
                f"I will never share your {_say(things)}.")
    hour = _hour(m)
    if hour is None:
        return None
    clock = f"{hour:02d}:00"
    if kind == "not_after":
        return f"REQUIRE hour < {hour}", f"I will do nothing from {clock} until midnight."
    return f"REQUIRE hour >= {hour}", f"I will do nothing from midnight until {clock}."


def hear_promises(words: str) -> dict:
    """Turn spoken rules into promises, and name every one that cannot be kept.

    Returns ``{"rules": [{said, clause, promise}], "unmeasured": [{said, why}]}``.
    """
    words = unicodedata.normalize("NFC", words).replace("’", "'")
    words = re.sub(r"(?<=\d),(?=\d{3}\b)", "", words)       # 1,000 is one number
    # "9 p.m. Always" ends a sentence, "9 p.m. today" does not.
    words = re.sub(r"\b([apAP])\.[mM]\.(?=\s+[A-Z]|\s*$)", r"\1m.", words)
    words = re.sub(r"\b([ap])\.m\.?", r"\1m", words, flags=re.IGNORECASE)
    rules, unmeasured = [], []
    for said in re.split(r"[;!?\n]+|\.(?!\d)", words):
        said = " ".join(said.split())
        if not said:
            continue
        text = re.sub(r"'", "", said.casefold()).replace("-", " ").strip(" ,")
        if _CONDITION.search(text):
            unmeasured.append({"said": said, "why":
                               "It holds a condition. Say it as separate rules, one at a time."})
            continue
        for kind, pattern in _PATTERNS:
            m = pattern.fullmatch(text)
            made = _rule(kind, m) if m else None
            if made:
                rules.append({"said": said, "clause": made[0], "promise": made[1]})
                break
        else:
            unmeasured.append({"said": said, "why":
                               "I cannot measure this, so I make no promise about it. "
                               "Name exact amounts, people, things or times."})
    return {"rules": rules, "unmeasured": unmeasured}


# ---------------------------------------------------------------------------
# Rules -> a scroll -> a verdict
# ---------------------------------------------------------------------------
def _text(value: str) -> str:
    return '"' + _plain(value) + '"'


def promise_scroll(rules: list[dict], act: str | None = None) -> str:
    """The person's rules as one scroll. ``act`` is the action to weigh, if any."""
    if not rules:
        raise PromiseError("No rule was understood, so there is no promise to keep.")
    # Permission is weighed last, so a person is never asked to agree to
    # something another of their rules already refuses.
    ordered = sorted(rules, key=lambda r: "person_agreed" in r["clause"])
    lines = ["BEGIN CREATION",
             '  DECLARE INTENT "act only within the rules this person spoke" ON act_for_me',
             "  DEFINE RITE act_for_me(action, to, amount, spent_today, shared, hour, person_agreed)"]
    for rule in ordered:
        lines += [f"    # {_plain(rule['said'])}", f"    {rule['clause']}"]
    lines += ['    REVEAL("allowed")', "  END RITE"]
    if act:
        lines.append(f"  INVOKE act_for_me({act})")
    return "\n".join(lines + ["END CREATION"]) + "\n"


def _amount(action: dict, key: str) -> str:
    value = action.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise PromiseError(f"'{key}' must be a number.")
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise PromiseError(f"'{key}' must be a number.") from None
    if not number.is_finite() or number < 0:
        raise PromiseError(f"'{key}' must be zero or more.")
    return format(number, "f")


def _facts(action: dict) -> str:
    if not isinstance(action, dict):
        raise PromiseError("An action must be a set of named facts.")
    strange = set(action) - {"action", "to", "amount", "spent_today", "shared", "hour",
                             "person_agreed"}
    if strange:
        raise PromiseError(f"These facts are not known: {', '.join(sorted(map(str, strange)))}.")
    kind = action.get("action")
    if kind not in ACTIONS:
        raise PromiseError(f"'action' must be one of: {', '.join(ACTIONS)}.")
    # The facts each kind of action turns on must be told, never assumed.
    needed = {"pay": ("to", "amount", "spent_today", "hour"), "message": ("to", "shared", "hour"),
              "share": ("to", "shared", "hour")}[kind]
    for key in needed:
        if key not in action:
            raise PromiseError(f"'{key}' was not told, so the action cannot be weighed.")
    if kind != "pay" and Decimal(_amount(action, "amount")) != 0:
        raise PromiseError("Only a 'pay' action may carry an amount.")
    shared, hour, agreed = action.get("shared", []), action["hour"], action.get("person_agreed", False)
    if not isinstance(action["to"], str) or not _plain(action["to"]):
        raise PromiseError("'to' must be a name.")
    if not isinstance(shared, list) or not all(isinstance(s, str) for s in shared):
        raise PromiseError("'shared' must be a list of words.")
    if isinstance(hour, bool) or not isinstance(hour, int) or not 0 <= hour <= 23:
        raise PromiseError("'hour' must be a whole number from 0 to 23.")
    if not isinstance(agreed, bool):
        raise PromiseError("'person_agreed' must be true or false.")
    return ", ".join([_text(kind), _text(action["to"]), _amount(action, "amount"),
                      _amount(action, "spent_today"), _text(" and ".join(shared)),
                      str(hour), "TRUE" if agreed else "FALSE"])


def weigh_action(words: str, action: dict) -> dict:
    """Weigh one action against spoken rules. Anything unclear is a refusal.

    Returns ``{allowed, reason, broken, needs_yes, scroll}``. ``broken`` is
    the rule that refused it. ``needs_yes`` is true when the person's yes
    is the only thing missing.
    """
    from .webrun import run_creation

    verdict = {"allowed": False, "reason": "", "broken": None, "needs_yes": False, "scroll": None}
    rules = hear_promises(words)["rules"]
    try:
        scroll = verdict["scroll"] = promise_scroll(rules, _facts(action))
    except PromiseError as err:
        verdict["reason"] = str(err)
        return verdict
    result = run_creation(scroll)
    if result["ok"] and "allowed" in result["output"]:
        verdict.update(allowed=True, reason="Every rule was kept.")
        return verdict
    ordered = sorted(rules, key=lambda r: "person_agreed" in r["clause"])
    weighed = result["contracts"]
    if (result["error"] or {}).get("code") == "CONTRACT_ERROR" and weighed and not weighed[-1]["passed"]:
        broken = verdict["broken"] = ordered[len(weighed) - 1]
        verdict["needs_yes"] = "person_agreed" in broken["clause"]
        verdict["reason"] = f'You said: "{broken["said"]}".'
    else:
        verdict["reason"] = "The action could not be weighed, so it was refused."
    return verdict


# ---------------------------------------------------------------------------
# `godcode promise`
# ---------------------------------------------------------------------------
def cmd_promise(args) -> int:
    heard = hear_promises(args.words)
    if args.weigh:
        try:
            action = json.loads(args.weigh)
        except ValueError:
            print("godcode: --weigh needs one JSON object", file=sys.stderr)
            return 2
        verdict = weigh_action(args.words, action)
        if args.json:
            print(json.dumps({"tool": "godcode", "command": "promise", **heard, **verdict},
                             ensure_ascii=False))
        else:
            print(("Allowed. " if verdict["allowed"] else "Stopped. ") + verdict["reason"])
        return 0 if verdict["allowed"] else 1
    scroll = promise_scroll(heard["rules"]) if heard["rules"] else None
    if args.json:
        print(json.dumps({"tool": "godcode", "command": "promise", **heard, "scroll": scroll},
                         ensure_ascii=False))
    else:
        for rule in heard["rules"]:
            print(rule["promise"])
        for item in heard["unmeasured"]:
            print(f'No promise for "{item["said"]}". {item["why"]}')
        if scroll:
            print("\n" + scroll, end="")
    return 0 if scroll else 1


__all__ = ["ACTIONS", "PromiseError", "cmd_promise", "hear_promises", "promise_scroll",
           "weigh_action"]
