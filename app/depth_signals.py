"""Deterministic depth signals -- the observations a probe decision could rest on.

T1.27 failed because "is there anything worth asking about" is a judgement, and this model
judges badly (§7.10). These are OBSERVATIONS instead: computed in Python, no model, perfectly
reproducible, and each one corresponds to a move a real interviewer makes.

No thresholds or probe rules live here. This module only reports what it finds, so the
question "do these separate a complete answer from an incomplete one" can be asked before any
rule is built on top.
"""

from __future__ import annotations

import functools
import re

from . import fields

# A figure is "verified" when the candidate says how they know it.
_MEASURED = (r"measur|benchmark|profil|trac(e|ed|ing)|logg|logs|monitor|instrument|"
             r"test(ed|ing)?|count(ed)?|track(ed)?|showed|verif|check(ed)?|explain analyze|"
             r"p9\d|percentile|dashboard|metric|a/b|experiment")
MEASURED = re.compile(r"\b(" + _MEASURED + r")\w*", re.I)

# A spelled-out number is only a FIGURE when a unit follows it. Without that, "one layer up",
# "no one else" and "seven years" of service all read as unverified claims, and the focus
# selector asks a candidate how they measured their own job title (log 8.19). Digits count
# alone -- nobody writes "42" incidentally.
_UNITS = (r"%|percent|ms|milliseconds?|seconds?|minutes?|hours?|days?|weeks?|months?|"
          r"years?|k|m|x|thousand|million|billion|times|requests?|users?|people|engineers?|"
          r"services?|rows?|queries|deploys?|jobs?|gb|mb|kb|tb|a day|an hour|a week")
_SPELLED = (r"one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|"
            r"sixty|seventy|eighty|ninety|hundred|thousand|million")


def _number(units: str, more: str = "") -> re.Pattern:
    unit = "(?:" + units + ")"
    # A field's own units take no "one": "one patient's rhythm changed" names a person.
    extra = (r"|(?:" + _SPELLED.replace("one|", "", 1) + r")\s+(?:" + more + ")") if more else ""
    return re.compile(r"\b(\d+(?:[.,]\d+)?\s*" + unit + r"?|(?:" + _SPELLED + r")\s+" + unit
                      + extra + r")\b", re.I)


NUMBER = _number(_UNITS)


@functools.cache
def patterns(field: str | None = None) -> tuple[re.Pattern, re.Pattern]:
    """NUMBER and MEASURED for a field: software's, with the field's own words added. Software
    and an unknown field get the two above unchanged."""
    f = fields.FIELDS.get(field or fields.SOFTWARE)
    if f is None or not (f.units or f.measured):
        return NUMBER, MEASURED
    return (_number(_UNITS, "|".join(f.units)),
            re.compile(r"\b(" + _MEASURED + "".join("|" + m for m in f.measured) + r")\w*",
                       re.I))


VAGUE = re.compile(
    r"\b(a lot|lots|loads|plenty|quite a few|quite a bit|several|many|most|a bit|a while|"
    r"pretty|fairly|somewhat|kind of|sort of|a fair amount|big|huge|massive|tiny|"
    r"much (?:faster|slower|better|worse|bigger)|way (?:faster|slower|better))\b", re.I)

ASSERTED = re.compile(
    r"\b(it worked|worked (?:out |well|fine)|went (?:well|fine|smoothly)|was (?:great|good|fine|"
    r"better|successful)|no (?:problems|issues)|all good|turned out (?:well|fine)|"
    r"was the right call|it was fine)\b", re.I)


def only_claimed(text: str, field: str | None = None) -> bool:
    """An outcome claimed ("after that it went well") with no figure to show it."""
    return bool(ASSERTED.search(text or "")) and not patterns(field)[0].search(text or "")


SKIPPED = re.compile(
    r"\b(so we|so i just|and then it|eventually|in the end|ended up|anyway|"
    r"basically (?:we|i)|we just|i just)\b", re.I)

FIRST_SG = re.compile(r"\b(i|my|me|mine)\b", re.I)
FIRST_PL = re.compile(r"\b(we|our|us|ours)\b", re.I)

_DENIAL = re.compile(r"\b(?:never|not|no|without|nobody|none|nothing)\b|n['’]t\b", re.I)


def is_measured(text, field=None):
    """MEASURED, less a match denied in its own clause ("there's no measurement", "our analytics
    didn't track it"): 4 of 466 stored answers (25/11). Pacing only: `observe.deterministic`
    still scores `measurement_stated` with MEASURED, so reports and their cache do not move."""
    t = text or ""
    for m in patterns(field)[1].finditer(t):
        clause = re.split(r"[.!?;,]", t[:m.start()])[-1].split()[-4:]
        if not _DENIAL.search(" ".join(clause)):
            return True
    return False


# Evidence stated, which spends the MEASURE follow-up: a loose match here skips a follow-up
# still owed. A strong word counts alone. A weak one is a step ("we tested it") or another
# sense ("showed up", "the depot dashboard") unless a figure or a finding follows it in its
# sentence. Against blind labels of the result gold set (V1.3 P2, 03/12/2026) this credits 15
# of 29 answers with evidence and 4 of 51 without on the holdout; the word list it replaced
# credited 9 and 3.
_STRONG = (r"measur|benchmark|profil|logg|logs|instrument|verif|explain analyze|p9\d|"
           r"percentile|metric|a/b|experiment")
_WEAK = re.compile(r"\b(?:test(?:ed|ing|s)?|count(?:ed|s)?|check(?:ed|s|ing)?|showed|"
                   r"trac(?:e|ed|ing)|track(?:ed|ing)?|monitor|dashboard|sample)\b", re.I)
_FINDING = re.compile(
    r"\b(?:found|find|showed (?:that|me|us|him|her|them)|came back|turned out|dropped|fell|"
    r"rose|went (?:up|down|from|to)|stayed|caught|fired|was (?:down|up)|"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|all|none) of (?:the |them|\w+))\b",
    re.I)
# A metric named as kept, finding or not: "we started tracking the rate of out of order
# events" was asked what it measured (live, 27/11). Added after the holdout was measured.
_NAMED_METRIC = re.compile(r"\b(?:track|monitor|measur|count)\w* (?:the )?(?:rate|number|"
                           r"count|percentage|share) of\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+")


@functools.cache
def _strong(field: str | None) -> re.Pattern:
    f = fields.FIELDS.get(field or fields.SOFTWARE)
    extra = "".join("|" + re.escape(m) for m in (f.measured if f else ()))
    return re.compile(r"\b(?:" + _STRONG + extra + r")\w*", re.I)


def _denied(sentence: str, start: int) -> bool:
    return bool(_DENIAL.search(" ".join(sentence[:start].split(",")[-1].split()[-4:])))


def _undenied(pat: re.Pattern, text: str) -> bool:
    t = text or ""
    for m in pat.finditer(t):
        clause = re.split(r"[.!?;,]", t[:m.start()])[-1].split()[-4:]
        if not _DENIAL.search(" ".join(clause)):
            return True
    return False


# A design answer is hypothetical, so a measure it names is the answer whether or not anything
# was found: "I would monitor latency and errors". The labels above hold no design answers, so
# design questions keep the word list from before 03/12.
_NAMED = (r"measur|benchmark|profil(?:ed|ing|er)|monitor(?:ed|ing)?\b|instrument(?:ed|ing)|"
          r"track(?:ed|ing)|metrics?\b|dashboards?\b|p9\d|percentiles?|a/b test")


@functools.cache
def _named(field: str | None) -> re.Pattern:
    f = fields.FIELDS.get(field or fields.SOFTWARE)
    extra = "".join("|" + re.escape(m) for m in (f.measured if f else ()))
    return re.compile(r"\b(?:" + _NAMED + extra + ")", re.I)


def names_measure(text, field=None):
    """A measure named, planned or done, and not denied in its own clause."""
    return _undenied(_named(field), text)


def states_measure(text, field=None):
    """Evidence of how they know, not denied in its own clause."""
    number = patterns(field)[0]
    for s in _SENTENCE.split(text or ""):
        for pat in (_strong(field), _NAMED_METRIC):
            if any(not _denied(s, m.start()) for m in pat.finditer(s)):
                return True
        for m in _WEAK.finditer(s):
            rest = s[m.end():]
            if not _denied(s, m.start()) and (re.search(r"\d", rest) or number.search(rest)
                                               or _FINDING.search(rest)):
                return True
    return False


def signals(text, field=None):
    """Return {signal_name: count}. Pure function of the text and the field."""
    t = text or ""
    numbers = patterns(field)[0].findall(t)
    measured = is_measured(t, field)
    sg, pl = len(FIRST_SG.findall(t)), len(FIRST_PL.findall(t))
    return {
        # a figure stated with no account of how it was established
        "unverified": len(numbers) if (numbers and not measured) else 0,
        "vague": len(VAGUE.findall(t)),
        "asserted": len(ASSERTED.findall(t)),
        "skipped": len(SKIPPED.findall(t)),
        # credited to the team with the candidate's own part unstated
        "attribution": pl if (pl > 0 and sg == 0) else 0,
    }


def total(text):
    return sum(signals(text).values())


def describe(text):
    s = signals(text)
    return ", ".join("%s=%d" % (k, v) for k, v in s.items() if v) or "none"
