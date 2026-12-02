"""Which KIND of follow-up to ask next. Log section 8.18.

Measured over 2,442 turns: a question gets ~2.2 follow-ups but only ~1.6 distinct requests,
and the collapse is at probe 2 with no cliff after it. The model uses 11.4 distinct request
types across a session and re-uses one already spent on the current question 64% of the time.
The variety is there; nothing asks for it.

So this module asks. It is the same move as section 7.10 -- derive it, never ask the model
for it -- applied one level up, from the WORDING of a probe to its INTENT. The model still
writes the sentence; it no longer chooses what the sentence is for.

Three sources, in order, all deterministic:

  signals   what the last answer is missing, from app/depth_signals.py. A figure with no
            account of how it was established asks for MEASURE; credit to "we" with the
            candidate's own part unstated asks for ROLE.
  criteria  the phase's own `rubric_criteria`, which is what the session will be scored on.
            Asking about what is scored is the whole point of the interview.
  ladder    a fixed fallback order, so there is always an unused type to reach for.

Nothing here calls a model, so it costs no latency and is decidable in a test.
"""

from __future__ import annotations

import re

from .depth_signals import FIRST_SG, names_measure, patterns, signals, states_measure

# The closed set. Each is a distinct thing an interviewer wants, phrased as the instruction
# that goes into the prompt.
FOCUS = {
    "STEPS": "what they actually did, step by step",
    "REASON": "why they chose that, and what they weighed against it",
    "MEASURE": "how they know -- the numbers, and how they were established",
    "OUTCOME": "what happened in the end, and how they knew it worked",
    "ROLE": "which parts were theirs personally, as opposed to the team's",
    "CHALLENGE": "the hardest part, or what went wrong along the way",
    "ALTERNATIVE": "what else they considered, or would do differently now",
    "LESSON": "what they took from it that changed how they work",
    "CONTEXT": "the situation around it -- scale, constraints, who was involved",
    "DURATION": "how long it took, and how much of that was which part",
}

# Design and case questions are hypothetical, and the model speaks the focus as written: "what
# went wrong along the way" became "What went wrong along the way?" about an office move nobody
# had made (15/11). The same requests in the conditional.
DESIGN_FOCUS = {
    "STEPS": "what they would do, step by step",
    "REASON": "why they would choose that, and what they would weigh against it",
    "MEASURE": "how they would know it works -- what they would measure, and how",
    "OUTCOME": "what outcome they would expect, and how they would tell if it works",
    "ROLE": "which parts they would own personally, as opposed to the team's",
    "CHALLENGE": "what would be hardest, or what could go wrong",
    "ALTERNATIVE": "what else they would consider instead",
    "LESSON": "what they would expect to learn from it",
    "CONTEXT": "the constraints that would shape it -- scale, limits, who is involved",
    "DURATION": "how long it would take, and which part would take longest",
}

# Signals map to the request that answers them. Ordered: the first firing signal wins.
FROM_SIGNAL = [
    ("unverified", "MEASURE"),
    ("attribution", "ROLE"),
    ("asserted", "OUTCOME"),
    ("vague", "MEASURE"),
    ("skipped", "STEPS"),
]

# `rubric_criteria` names what the answer is scored on, so an unmet criterion is a question
# worth asking. Criteria with no natural probe (first_person is covered by ROLE) are mapped.
FROM_CRITERION = {
    "sets_context": "CONTEXT",
    "describes_action": "STEPS",
    "states_outcome": "OUTCOME",
    "first_person": "ROLE",
    "specific_detail": "MEASURE",
    "measurement_stated": "MEASURE",
}

# Reached only when signals and criteria are exhausted. Ordered by what an interviewer
# usually wants next rather than alphabetically.
LADDER = ["STEPS", "REASON", "OUTCOME", "MEASURE", "CHALLENGE", "ROLE",
          "ALTERNATIVE", "LESSON", "CONTEXT", "DURATION"]

# Detection lexicon for validating what came back. Stem-based, but NOT on single common words
# that appear incidentally: bare "instead" and "process" made "Why did you choose to approach
# this colleague ... instead of through a formal review process?" classify as ALTERNATIVE and
# STEPS, so a REASON question already asked on that question was accepted as a fresh request
# and spoken twice (log 9.7). Generosity was the right trade when substituting meant one canned
# sentence per focus; with variants it is not.
#
# TEMPLATE below is the second definition of this same vocabulary, and the two disagreed:
# eleven of its thirty reviewed lines did not classify as their own focus. Every one of those
# is a DEMONSTRATED false negative -- a natural interviewer question the regex could not name --
# and the three worst lanes for detecting the requested focus in the model's own probe (STEPS
# 35%, CONTEXT 42%, MEASURE 43% over 12 stored sessions) were exactly the ones whose templates
# failed. The clauses that close the gap are marked `# TEMPLATE` and each is a bounded question
# form, not a topical keyword, for the reason above. `test_focus.py` pins the invariant.
_PATTERNS = {
    "MEASURE": r"measur|metric|number|how (much|many|fast|long)|quantif|benchmark|profil|"
               # "for sure": a floor line, "So, how did you know for sure that the reminders
               # actually led to ...?", named nothing and was refused (26/11).
               r"how do you know|how did you know (?:for (?:sure|certain) )?(?:that|whether|if)|"
               r"what data|p9\d|"
               # Three head nouns added to the bounded quantity slot, and the opening widened.
               # The `determine` family reached six rejected lines over two live sessions and
               # cleared D1's three-example bar; four of them are recovered here.
               #
               # The opening accepts "how you determined" because the harness's own hedge-strip
               # rewrites "Can you walk me through how you determined X?" into that form,
               # which the old clause could not match: a defect in our own pipeline, not a
               # new family.
               #
               # A generic `determine\b` with a `(?!which|what|who)` lookahead was measured
               # and REJECTED. It catches two more lines and takes seven false positives with
               # them, every one the person/object noun phrase D1 names as the hazard ("how
               # did you determine the colleague who reviewed it"). It read clean against 128
               # stored lines because the corpus holds no such shape, which is section 5's
               # lesson: a 719-utterance sweep found one, seven adversarial sentences found
               # seven. So the measurable head noun stays load-bearing and only the modifier
               # slot moves.
               #
               # The enumerated adjective slot was fitted to the six lines available when it
               # was written and did not survive a seventh -- "the AVERAGE TURNAROUND time"
               # failed while containing the head noun. Any few words are allowed before the
               # noun now, bounded instead by what separates the two families structurally: a
               # measurable noun followed by an INFINITIVE is a judgement about when or
               # whether to act ("the right time TO give him that feedback"), while a
               # measurement continues with of, for or across. Ten positives, nineteen
               # adversarial negatives clean, and 13 verdicts changed across 495 stored lines,
               # all of them real measurement questions.
               #
               # `determine that ...` no longer requires a time unit: establishing a
               # PROPOSITION is a measurement question whatever the proposition is about, and
               # the hazard shapes all take "the", "which" or "who" rather than "that".
               #
               # `percentage` was measured for the noun list and REJECTED, leaving one stored
               # line ("the correct percentage of undercounted orders") unclassified. The
               # infinitive bound only reaches an infinitive ADJACENT to the noun, and
               # "percentage of the team to reassign" puts one out of its range -- a percentage
               # of PEOPLE is ordinary English in a way that a rate or a latency of people is
               # not, so it is the one candidate noun that reopens the selection hazard.
               r"percentile|baseline|how (?:did you |you )(?:determined?|establish(?:ed)?) "
               r"(?:the |a |an )?(?:[\w-]+ ){0,4}?"
               r"(?:frequency|time|impact|threshold|duration|rate|latency|throughput)\b"
               r"(?! to\b)|"
               r"how (?:did you |you )(?:determined?|establish(?:ed)?) that\b|"
               r"how did you know (?:the )?(?:(?:optimal|expected) )?timeframe\b|"
               # TEMPLATE. Bounded by the epistemic infinitive: "looking at" alone is a
               # question about documents or dashboards, "looking at to tell/know" is a
               # question about the evidence a judgement rested on.
               r"looking at to (?:tell|know)\b|"
               # "How did you know the old report was undercounting?": how they knew a clause
               # was true, as "how did you know that" already is. 21 of 1,018 stored lines in
               # this form named nothing and were charged whatever was requested (review,
               # 25/11). Not when/which/who forms, which ask something else.
               r"how (?:did|do|would) you know (?!when\b|which\b|who\b|what\b|where\b|how\b|"
               r"that\b)(?:(?!who\b)[\w'-]+ ){1,6}?(?:was|wasn|were|weren|had|would|could|is|"
               r"are|worked|felt|kept|led|needed|caused|solved|did)\b",
    # The model's usual ROLE line, "Which parts of that plan were yours personally?", and "your
    # specific role" named nothing: 16 of 1,018 stored lines (25/11), so a ROLE line asked when
    # another focus was requested was charged that focus. The wide object slot takes only
    # "yours" or "your responsibility": "which parts of the plan were you worried about" is not
    # ROLE. No "current" or "previous": "your current role" is the job. "personally yours": a
    # floor line, "Which of those two requests was personally yours ...?", was refused (26/11).
    "ROLE": r"\byou personally\b|\b(?:yours personally|personally yours)\b|"
            r"your (?:own |specific |personal |individual |exact )?"
            r"(?:part|role|contributions?|responsibility)\b|"
            # TEMPLATE. `were you` already carried "which parts were you responsible for";
            # the optional object is what "which parts of that were yours" needs.
            r"which parts (?:of (?:that|it|this) )?were you|"
            r"which parts? (?:of [^?]{1,60}? )?(?:was|were) (?:specifically )?"
            r"(?:yours\b|your (?:own |personal )?responsibility)|"
            r"what did you do|were you the",
    # `result` only in outcome question forms. As a data noun ("interpretations of the results",
    # "benchmark results", "the blood result") it named 7 of 1,018 stored lines OUTCOME (25/11).
    "OUTCOME": r"outcome|what happened|end (up|result)|"
               r"how (?:did|would) (it|that|this) (?:\w+ ){0,2}?(go|land|turn out)|"
               r"what (?:was|were) the (?:end |final |overall |actual )?results?\b|"
               r"\bresults? (?:would|will) (?:show|tell|prove)\b|"
               r"\bresults? of (?:that|this|it|those|these)\b|"
               r"\b(?:did|would|will) (?:that|it|this)(?: \w+)? result in\b|"
               r"resulted (?:in|from)\b|"
               r"as a result\b|in the end|was it successful|what (?:was|is) the impact|"
               # OUTCOME's own wording asks "how they knew it worked"; read as MEASURE alone, the
               # line left OUTCOME owed after it was answered (Groq, 25/11).
               r"how (?:did|do|would) you know (?:it|that|this|the \w+)(?: \w+){0,2}? "
               r"(?:worked|was working|had worked|is working)\b"
               r"(?! (?:late|on|with|for|overtime|together|at|through)\b)",
    "STEPS": r"step|walk (me )?through|"
             r"how did you (do|approach|go about|handle|address|resolve|fix)|"
             r"what did you (?:\w+ ){0,3}?do\b|"
             r"did you (?:conduct|perform|carry out|run)\b|"
             r"what did you do (?:first|next)|what specific changes (?:did|would) you make|"
             r"what specific changes did you suggest (?:they|the team|your team) make|"
             r"sequence|first thing you did",
    "REASON": r"\bwhy\b|reason|what made you|rationale|weigh|trade.?off|instead of|"
              r"what led you|what made (?:the|this|that) [^?]{1,120} important to you\b|"
              r"thinking behind",
    "CHALLENGE": r"hard(est)?|difficult|challeng|(?:went|go|goes) wrong|problem|obstacle|struggl|"
                 r"tricky|blocker|what (?:happens|would happen) (?:if|when)|"
                 r"how (?:would|do) you handle .*(?:unavailable|down|outage)|"
                 r"what breaks first|how (?:does|would) .* behave (?:if|when)|failure mode|"
                 r"most trouble|gave you trouble",
    "ALTERNATIVE": r"alternativ|what else|other option|differently|considered|"
                   # `you rule[d]? out`, not a bare `ruled out`: the loose form matched the
                   # statement "we ruled out the null hypothesis in the analysis".
                   r"would you change|you rule[d]? out|another way",
    "LESSON": r"learn|lesson|take(away)?|changed how|since then|next time|"
              r"do differently now|stayed with you",
    "CONTEXT": r"context|situation|scale|how (big|large|many people)|who else|team size|"
               r"background|constraint|what was the nature of (?:this|that|the)\b|"
               r"what kind of data were you (?:adding|storing|migrating|backfilling)\b|"
               # `setup around`, not a bare `setup`: "what was the setup COST of the new
               # vendor" is a budget question and the looser form matched it.
               r"setup around",
    "DURATION": r"how long|duration|timeline|how much time|weeks|months|took you|timeframe",
}
_COMPILED = {k: re.compile(v, re.I) for k, v in _PATTERNS.items()}

# Spoken when the model returns a line that is not the focus that was asked for. Plain and
# short by design -- these exist so a mis-targeted turn still asks something useful. Each one
# says what it asks about: "Why that one?" was spoken after a self-introduction and gave the
# candidate nothing to go on (27/11/2026).
#
# Several per focus, because one fixed string per focus is spoken verbatim every time that
# focus fires, and CONTEXT fired four times in one session: "What was the scale of that?" was
# asked about a codebase, a queue, and a one-on-one conversation, where the candidate answered
# "I'm not sure scale applies to a coffee chat" (log 9.7). The repetition guard never saw any
# of it -- substitution happens after the guards run. `template()` below is what stops it.
TEMPLATE = {
    "STEPS": ("What did you actually do, step by step?",
              "Walk me through what you did there.",
              "What was the first thing you did about it?"),
    "REASON": ("Why did you choose that approach?",
               "What made you decide to do it that way?",
               "What was your reasoning behind that decision?"),
    "MEASURE": ("How did you measure the effect of that?",
                # Was "How did you know it worked?", which is the only template that made a
                # CLAIM rather than a request: it asserts the thing worked. Live it was spoken
                # to "I took the fast option and it cost us a sprint later", and again to a
                # candidate who had not yet said what happened at all -- two of the three
                # contradictory templates in 72 turns, and the same sentence both times.
                #
                # Gating it on an explicit success claim was measured and rejected: the
                # `ASSERTED` signal fires on 0 of those 72 utterances, so the gate would never
                # open and the filter would be dead machinery. A premise-free line costs
                # nothing and, unlike its predecessor, classifies as MEASURE.
                "How did you know whether it was working?",
                "What numbers or signals were you watching to tell?"),
    "OUTCOME": ("What happened in the end?",
                "How did that turn out for the people involved?",
                "Where did things end up after that?"),
    "ROLE": ("Which parts of that work were yours personally?",
             "What was your own part in that work?",
             "What did you do yourself, rather than the team?"),
    "CHALLENGE": ("What was the hardest part of that?",
                  "What gave you the most trouble there?",
                  "Where did that work get difficult?"),
    "ALTERNATIVE": ("What other options did you consider?",
                    "What options did you rule out along the way?",
                    "Was there another way you could have done it?"),
    "LESSON": ("What did you take away from that experience?",
               # The one line where the TEMPLATE moves rather than the regex. LESSON already
               # carries `next time`, and widening it to a bare `differently` would hand every
               # ALTERNATIVE question a LESSON label as well.
               "What would you do differently next time?",
               "What has stayed with you from that experience?"),
    "CONTEXT": ("How big was the system or team you were working with?",
                "What was the setup around that work?",
                "Who else was involved in that work?"),
    "DURATION": ("How long did that take?",
                 "Over what sort of timeframe did that happen?",
                 "How long were you working on it?"),
}

# Design questions are hypothetical. They need their own reviewed fallbacks because the
# ordinary templates deliberately speak about completed work ("What did you...?"), which
# can turn a system-design exercise into a false premise about the candidate's experience.
# Every variant remains a single request from the existing closed focus vocabulary.
DESIGN_TEMPLATE = {
    "ALTERNATIVE": (
        "What else would you consider?",
        "Which alternative would you compare against it?",
        "What other option would you compare?",
    ),
    "CHALLENGE": (
        "What would be hardest about this design?",
        "Where would this design be most difficult?",
        "What would be the hardest implementation risk?",
    ),
    "MEASURE": (
        "How would you measure whether it works?",
        "What data would validate it?",
        "Which metric would show the design is working?",
    ),
    "REASON": (
        "Why would you choose that approach?",
        "What trade-off would justify that choice?",
        "What reason would make that option preferable?",
    ),
    "STEPS": (
        "How would you implement it step by step?",
        "What would the first implementation step be?",
        "What specific changes would you make first?",
    ),
    "CONTEXT": (
        "What constraints would shape the design?",
        "What scale would the design need to support?",
        "What context would matter most here?",
    ),
    "ROLE": (
        "What would your own part be?",
        "Which parts would you personally own?",
        "What would your role be in implementing it?",
    ),
    "OUTCOME": (
        "What outcome would you expect?",
        "What result would show success?",
        "Where would you expect it to end up?",
    ),
    "LESSON": (
        "What would you expect to learn?",
        "Which lesson would this design test?",
        "What learning would you carry forward?",
    ),
    "DURATION": (
        "What timeline would you expect?",
        "What duration would implementation require?",
        "Would the implementation span weeks or months?",
    ),
}

DESIGN_REASK = "How would you approach this design?"


def template(focus: str, spoken: set[str] | None = None) -> str:
    """A line for this focus that has not been spoken in this SESSION yet.

    Scoped to the session, not the question: all four repeats measured in 9.7 were on
    different questions, so a per-question check could not have caught any of them. Falls back
    to the first variant once they are exhausted, which is honest -- three usable phrasings is
    what exists, and inventing a fourth here would put an unreviewed line in the interviewer's
    mouth.
    """
    variants = TEMPLATE[focus]
    spoken = spoken or set()
    return next((v for v in variants if v not in spoken), variants[0])


def design_template(request: str, spoken: set[str] | None = None) -> str:
    """A future-conditional design line not yet spoken in this session."""
    variants = DESIGN_TEMPLATE[request]
    spoken = spoken or set()
    return next((line for line in variants if line not in spoken), variants[0])


# A candidate saying they have nothing to say. There is no gap in an answer that is not
# there, so asking a well-chosen question about it is worse than not asking: measured live,
# "I've not really shipped anything big enough to go wrong yet" was answered with "How did
# you measure that?" (log 8.22).
_NO_CONTENT = re.compile(
    r"\b(?:"
    r"nothing (?:comes to mind|springs to mind|really)"
    r"|(?:can'?t|cannot|could not|couldn'?t) (?:really )?(?:think of|recall|remember)"
    r"|(?:i )?(?:have ?n'?t|had ?n'?t|has ?n'?t|have not|had not|never|not really|don'?t think"
    r" i(?:'ve| have)?) ?(?:\w+ ){0,3}?(?:done|had|got|shipped|built|worked|been|encountered|"
    r"come across|dealt with|run into|hit)"
    r"|no experience"
    r"|(?:that|it)'?s not (?:been )?(?:my|our) (?:work|area|job)"
    r"|not (?:my|our) (?:area|job|work)"
    r")\b", re.I)


def is_contentless(utterance: str) -> bool:
    """Did the candidate say they have nothing to offer here?

    Deliberately narrow: it looks for the candidate SAYING SO, not for a short answer. A
    two-word answer can be a real one, and treating brevity as emptiness would suppress
    probing exactly where probing is most useful.
    """
    return bool(_NO_CONTENT.search(utterance or ""))


def classify(say: str) -> set[str]:
    """Which requests does this line make? A line may legitimately make more than one."""
    return {k for k, rx in _COMPILED.items() if rx.search(say or "")}


# A wh-word that opens a clause: at the start, or after a comma, a dash or "and". "When" and
# "where" ask only before a verb: "When you split the table, how big was the team and what
# held you back?" sets the scene and asks twice.
_ASK_OPENS = re.compile(r"(?:^|[,;:\u2013\u2014]\s*|\s-\s*|\band\s+)"
                        r"(?:(?:what|how|who|why|which)\b|(?:when|where)\s+(?:did|was|were|do|"
                        r"does|is|are|had|has|have|would|will|could|can|should)\b)", re.I)


def is_form(say: str) -> bool:
    """Three or more asks in one line: "What was the situation, what did you do, and how did it
    turn out?" Two-part questions are kept (`runner.MAX_SAY_WORDS`); three is a form, and the
    live interview was asked one twice in a row (27/11). Read to the first question mark,
    where the spoken line ends."""
    first = (say or "").strip().split("?")[0]
    return len(_ASK_OPENS.findall(first)) >= 3


# Warmup and closing declare no `rubric_criteria`: nothing about them is scored, so there are
# no gaps for the signals to find. Running them anyway made the agent answer "I'm a platform
# engineer, seven years" with "How do you know? What did you measure?" -- the figure is real,
# the claim is not (log 8.19). These phases get a plain conversational ladder instead.
UNSCORED_LADDER = ["CONTEXT", "ROLE", "REASON", "STEPS", "OUTCOME"]


# Which observation part satisfies a criterion, so a criterion an earlier answer already
# supplied is not asked for again. Parts are extracted off the live path, so `seen` covers the
# answers BEFORE this one; the current utterance is the signal layer's job and it runs first.
SATISFIED_BY = {
    "sets_context": "situation",
    "describes_action": "action",
    "states_outcome": "result",
}


def answered(text: str, seen: set[str] | None = None,
             field: str | None = None, design: bool = False) -> set[str]:
    """Requests `text` has already answered. ROLE asks which parts were theirs as opposed to the
    team's, and is spent once they have spoken in the first person: 20 of 37 stored ROLE
    follow-ups came after they had ("Which parts of that were yours?" after "I recorded short
    videos", 15/11). The same check scores `first_person`.

    OUTCOME is spent once an earlier answer's extraction found a result (`seen`): the criteria
    already skip it, but the `asserted` signal and the ladder did not, so "so overall it worked
    well" asked for an outcome already given (review, 25/11).

    MEASURE is spent once evidence has been stated: the live interview said "we started
    tracking the rate of out-of-order events" and was asked what it measured (27/11). On a
    design question a measure named is enough, since nothing has been built to find anything."""
    got = {"ROLE"} if FIRST_SG.search(text) else set()
    if "result" in (seen or ()):
        got.add("OUTCOME")
    if (names_measure if design else states_measure)(text, field):
        got.add("MEASURE")
    return got


def next_focus(utterance: str, used: set[str], criteria: list[str] | None = None,
               ladder: list[str] | None = None,
               seen: set[str] | None = None,
               earlier: list[str] | None = None, field: str | None = None,
               design: bool = False) -> str | None:
    """The request type to ask for next. Never returns one already used on this question.

    `ladder` comes from the phase (`focus_ladder` in the plan), because a generic order does
    not fit every kind of question: a motivation question has no scale and a hypothetical
    design has no team, so CONTEXT and ROLE are nonsense on both (log 8.20). It falls through
    to the global ladder rather than returning None -- there are ten types and no question can
    spend them all, so there is always one left.

    `earlier` is this question's answers before `utterance`; what they and `utterance` have
    already answered (`answered`) is skipped like a used request. For the "we" signal this
    means their own part, once stated on the question, is not unstated because a later answer
    about the outcome says "we" (4 of the 20).
    """
    # None means "do not steer this turn": there is nothing in the answer to ask about, and
    # the right move is to put the question a different way, which is `reask`'s job.
    if is_contentless(utterance):
        return None
    earlier = earlier or []
    criteria = criteria or []
    ladder = ladder or (UNSCORED_LADDER if not criteria else [])
    used = used | answered(" ".join(earlier + [utterance]), seen, field, design)
    if criteria:
        for name, focus in FROM_SIGNAL:
            if signals(utterance, field).get(name) and focus not in used:
                return focus
        # The criteria say WHAT the answer is scored on; the ladder says what an interviewer
        # asks FIRST. Both already existed and the criteria loop returned in ITS order, so
        # the ladder's conversational tuning was unreachable whenever any criterion was
        # unmet. `sets_context` leads every scored phase, so CONTEXT won almost every
        # fallback turn -- 13 of 38 requests in one live interview, which spoke "What was the
        # scale of ...?" four times -- while the same phase's ladder ranks CONTEXT eighth of
        # nine, and `collaboration` leaves it out altogether.
        #
        # Same set of criteria, asked in the order the ladder already specifies.
        # A criterion with no observation part maps to None, which is never in `seen`, so
        # the deterministic text checks are not skipped by it; `answered` spends ROLE above.
        wanted = {FROM_CRITERION[c] for c in criteria
                  if FROM_CRITERION.get(c) and FROM_CRITERION[c] not in used
                  and SATISFIED_BY.get(c) not in (seen or set())}
        if wanted:
            for focus in list(ladder) + LADDER:
                if focus in wanted:
                    return focus
            # A criterion the ladder does not rank at all is still owed an ask.
            for c in criteria:
                focus = FROM_CRITERION.get(c)
                if focus in wanted:
                    return focus
    for focus in list(ladder) + LADDER:
        if focus not in used:
            return focus
    return "STEPS"


# Below this a first answer is too short for its wording to show a gap.
FLOOR_MIN_WORDS = 15
# The floor's requests the runner asks (Duy 26/11). MEASURE stays recorded only: on stored
# sessions 2 of its 6 requests were on a plain count ("I later moved 18,000 files").
FLOOR_LIVE = ("ROLE", "OUTCOME")
# The focuses a floor request keeps in the model's line. A claimed outcome is checked by how
# they knew as much as by what happened, as the field harness scores it (Duy 26/11): the 4
# stored speech repairs for OUTCOME that read MEASURE alone all asked how they knew it worked.
FLOOR_KEEPS = {"ROLE": {"ROLE"}, "OUTCOME": {"OUTCOME", "MEASURE"}}


def floor(utterance: str, criteria: list[str], earlier: list[str] | None = None,
          seen: set[str] | None = None, field: str | None = None) -> list[str]:
    """The follow-up floor (review Stage 2, Tier A): what a first answer leaves owed in its own
    words, in the order it would be asked; the runner asks the first of `FLOOR_LIVE`. ROLE for
    "we" with no "I"; OUTCOME for an outcome only claimed ("it went fine") with no figure
    anywhere; MEASURE for a figure with no account of how it was known, or size in vague words
    with no figure. Only what the phase scores (`criteria`), and nothing `answered` already
    spends.

    The review also required `result_check.states_change` to be false for OUTCOME. That test
    reads "worked" as a change, so it fired on 0 of the 10 claimed outcomes in the result gold
    set's dev half; no figure keeps the 4 the claim signal finds there and drops its 2 checkable
    outcomes. Both halves: 5 of 14 claimed, 1 of 73 checkable, 2 of 76 with none (25/11)."""
    if is_contentless(utterance) or len(utterance.split()) < FLOOR_MIN_WORDS:
        return []
    s = signals(utterance, field)
    spent = answered(" ".join((earlier or []) + [utterance]), seen)
    figure = patterns(field)[0].search(utterance)
    arms = []
    if "first_person" in criteria and s["attribution"] and "ROLE" not in spent:
        arms.append("ROLE")
    if ("states_outcome" in criteria and s["asserted"] and not figure
            and "OUTCOME" not in spent):
        arms.append("OUTCOME")
    if "measurement_stated" in criteria and (s["unverified"] or (s["vague"] and not figure)):
        arms.append("MEASURE")
    return arms


# A design question is a hypothetical, so it has no outcome, no team and no duration, and the
# ladder above mostly does not apply. What it does have is a part that is missing more often
# than any other: measured live, a fluent design answer named an approach, an alternative and
# a tradeoff, named nothing that could go wrong, and drew ZERO probes out of a budget of three
# (log 9.7). `ok` asks whether the reply answers the question, not whether the answer has a
# hole in it, and a long fluent answer reads as complete either way.
#
# Vocabulary, not judgement: this asks whether the candidate USED failure language, which is a
# fact about text. Whether the failure they named is the right one is exactly the judgement
# 9.6 measured as unscoreable, and nothing here attempts it.
_FAILURE = re.compile(
    r"\b(?:fail(?:s|ed|ing|ure)?|break(?:s|ing)?|broke|broken|crash(?:es|ed)?"
    r"|outage|unavailable|goes? down|went down|down(?:time)?|degrade[sd]?"
    r"|drift(?:s|ed|ing)?|race|contention|deadlock|starv(?:e|es|ed|ation)"
    r"|stale|inconsistent|partition(?:ed|s)?|split.brain|timeout|times? out"
    r"|overload(?:ed)?|thundering herd|hot ?key|lose|loses|lost|drop(?:s|ped)?"
    r"|retry storm|back ?pressure|cascad(?:e|es|ing)|corrupt(?:ed|ion)?)\b", re.I)


def design_gap(answers: list[str], covered: re.Pattern | None = None) -> str | None:
    """Which design part is missing and worth one deterministic follow-up? None if none is.

    Only failure. The other three parts (approach, alternative, tradeoff) are either
    volunteered or are a matter of how much the candidate chose to say; a missing failure
    mode is the one gap where an interviewer would reliably ask, and where the answer
    changes what the candidate learns about their own design.

    Returning None when the language is already there is the point, not a safeguard: asking
    what breaks after they have said what breaks is the redundancy that 9.7 measured on five
    of twenty-three lines.

    `covered` is a field's own words for the same thing; software's are `_FAILURE`.
    """
    return None if (covered or _FAILURE).search(" ".join(answers)) else "FAILURE"


def asks_for_gap(say: str, covered: re.Pattern | None = None) -> bool:
    """Does a reworded case line still use the words for what `design_gap` found missing?
    Recorded on each rewording, not enforced: a paraphrase can ask the same thing in other
    words. MiniLM similarity could not tell a specific rewording (0.28) from an off-request
    question (0.54) on 14/11's calibration."""
    return bool((covered or _FAILURE).search(say))


DESIGN_FOLLOW_UP = "What breaks first when this is under real load?"

# Duy 14/11: the case line is a reference the model rewords for the case at hand. Its own
# prompt, not the speech prompt: arm A's speech prompt names a software-engineering interview.
CASE_REWORD_SYSTEM = """You are an interviewer rewording one follow-up question for the case the candidate is answering.

Return only the question in "say".
- Ask for exactly what the follow-up below asks for. Change the wording, not the request.
- Fit it to this case by naming what the candidate described, in a few words.
- Write it in your own words: do not repeat the follow-up word for word.
- The case is hypothetical. Ask what would happen, not what did happen.
- One direct question, no preamble or acknowledgement, at most %d words.

FOLLOW-UP: %s"""
CASE_REWORD_WORDS = 20
# Local Qwen ran to 22 words naming a five-clinic rollout; past 25 it is a speech, not a line.
CASE_REWORD_MAX = 25

# Duy 28/11: the repair rewords the fixed line for the story rather than writing a line from the
# focus alone. Replayed on 169 stored repair cases with local Qwen, counting lines the repair
# accepts: 149 against 118 (the old prompt wrote 35 three-part lines), naming something the
# candidate said in 109 against 40, median 718 ms against 600. The cost is length and leading:
# 43 against 8 run past 25 words, and 34 against 24 suggest answers ("like..."). Asking for a
# shorter question, a 20-word limit, or no suggested answers each did worse.
REPAIR_REWORD = ("Reword this question so it fits the story the candidate is telling, naming what "
                 "they described in a few words. Ask about that same story: never ask for a new "
                 "example or a different time. Change the wording, not what it asks for, and keep "
                 "it to one short question.\nQUESTION TO REWORD: %s")


# These expressions recognise grammar rather than phase. Runner owns the phase gate; keeping
# the helpers pure makes it possible to prove that a non-design turn is never rewritten.
# Rewrites are intentionally finite. Unknown past-premise forms use a reviewed design
# template instead of a general-purpose conjugator that could put malformed speech on air.
_DESIGN_HOW_DID = re.compile(
    r"^How did you (?P<verb>handle|approach|implement|choose|decide|measure|test|"
    r"validate|detect|prevent|recover|scale|monitor|know)\b(?P<rest>[^?]*)\?$",
    re.I,
)
_DESIGN_WHAT_DID = re.compile(
    r"^What (?P<else>else )?did you "
    r"(?P<verb>consider|choose|implement|measure|test|monitor|do)\b"
    r"(?P<rest>[^?]*)\?$",
    re.I,
)
_DESIGN_WAS_CHALLENGE = re.compile(
    r"^What was the (?P<modifier>main |biggest |hardest )?challenge you faced"
    r"(?P<rest>[^?]*)\?$",
    re.I,
)
_DESIGN_DID_CHALLENGE = re.compile(
    r"^What challenge did you face(?P<rest>[^?]*)\?$",
    re.I,
)
_DESIGN_PAST_PREMISE = re.compile(
    r"^(?:How did you\b|What (?:else )?did you\b|What (?:was|were)\b.*\byou\b|"
    r"What (?:challenge|difficulty|problem) did you\b|"
    # A past premise that never says "you". Live, a design turn spoke "What was the hardest
    # part about IMPLEMENTING that sliding window rate limiter?" -- the candidate had
    # designed it and built nothing, and every branch above needs a second-person pronoun
    # the line does not contain. Detection is deliberately broader than
    # `rewrite_design_past_premise`, because failing to rewrite falls back to a reviewed
    # future-tense design template, which is safe, while failing to DETECT speaks the
    # premise.
    r"What (?:was|were)\b[^?]*\b(?:implementing|building|deploying|shipping|"
    r"launching|rolling out|running)\b|"
    # Past tense with the case as subject (15/11 field scripts, local and Gemini): "What went
    # wrong along the way?", "How long did that take to implement?", "How did that land with
    # the teams?". The focus wording is past tense and the model renders it as is.
    r"What went (?:wrong|well|badly|right)\b|What happened\b|"
    r"How (?:long )?did (?:it|that|this|they|the)\b|Did (?:it|that|this|they|the)\b|"
    r"What (?:was|were) the (?:outcome|result|impact|reaction)s?\b|"
    # A noun phrase between "What" and "did you" (28/11 case question): "What specific user
    # behavior or pain point did you identify...?". On the stored design and case lines it adds
    # three, all past premises, and nothing else.
    r"(?:What|Which)\b[^?]*?\bdid you (?!mean\b|say\b|just\b))",
    re.I,
)
_DESIGN_HOW_LONG_DID = re.compile(
    r"^How long did (?P<subject>it|that|this) take(?P<rest>[^?]*)\?$", re.I)
_DESIGN_HOW_DID_IT = re.compile(
    r"^How did (?P<subject>it|that|this) (?P<verb>land|go|work out|turn out)\b"
    r"(?P<rest>[^?]*)\?$", re.I)
_DESIGN_WENT_WRONG = re.compile(r"^What went wrong(?P<rest>[^?]*)\?$", re.I)


def design_past_premise(say: str) -> bool:
    """Whether a question presumes the hypothetical design was completed in the past."""
    return bool(_DESIGN_PAST_PREMISE.search((say or "").strip()))


def rewrite_design_past_premise(say: str) -> str | None:
    """Safely rewrite one of the finite reviewed past-premise forms."""
    line = (say or "").strip()
    if match := _DESIGN_HOW_DID.fullmatch(line):
        return "How would you %s%s?" % (
            match.group("verb").lower(), match.group("rest"))
    if match := _DESIGN_WHAT_DID.fullmatch(line):
        verb = match.group("verb").lower()
        opening = ("What else would you"
                   if match.group("else") or verb == "consider" else "What would you")
        return "%s %s%s?" % (opening, verb, match.group("rest"))
    if match := _DESIGN_WAS_CHALLENGE.fullmatch(line):
        modifier = (match.group("modifier") or "").lower()
        return "What would be the %schallenge%s?" % (modifier, match.group("rest"))
    if match := _DESIGN_DID_CHALLENGE.fullmatch(line):
        return "What challenge would you expect%s?" % match.group("rest")
    if match := _DESIGN_HOW_LONG_DID.fullmatch(line):
        return "How long would %s take%s?" % (
            match.group("subject").lower(), match.group("rest"))
    if match := _DESIGN_HOW_DID_IT.fullmatch(line):
        return "How would %s %s%s?" % (
            match.group("subject").lower(), match.group("verb").lower(), match.group("rest"))
    if match := _DESIGN_WENT_WRONG.fullmatch(line):
        return "What could go wrong%s?" % match.group("rest")
    return None


def wording(focus: str, design: bool = False) -> str:
    return (DESIGN_FOCUS if design else FOCUS)[focus]


def instruction(focus: str, design: bool = False) -> str:
    """The one line appended to the system prompt for this turn."""
    line = ("\n\nFor THIS turn, if you probe or reask, ask about %s. Ask only that, in one "
            "short question." % wording(focus, design))
    if design:
        line += " The case is hypothetical: ask what would happen, not what did happen."
    return line


# Focus pairs this model renders alike. MEASURE comes out as "how did you know X" and REASON
# as "what made you decide X"; for the same X those are one question, and the rotation cannot
# see it because the labels genuinely differ. The same species as the OUTCOME/REASON finding
# in the ladder log: the label is right and the rendering collapses.
CONFUSABLE = (frozenset({"MEASURE", "REASON"}),)

# Mirrors `embed.SIMILAR`, kept here so this module stays importable without the optional
# embedding path and so the threshold reads next to the rule that applies it.
SIMILAR_ENOUGH = 0.33

# Closed-class words. What survives is what the question is ABOUT, which is the part that has
# to change for a follow-up to be a new question rather than a rewording.
_FRAME = frozenset("""
a an the this that those these there here it its their his her your my our
i you he she we they them him us me
is are was were be been being am do does did done doing have has had having
can could will would shall should may might must
how what why when where which who whom whose
of on in at to for with about from by as into onto upon over under after before during
and or but not no nor so if then than because while
make makes made making take takes took taken get gets got go goes went gone
say says said tell tells told know knew known think thought thinks
decide decided decides choose chose chosen choosing determine determined determines
mean means meant use used uses using need needed needs want wanted wants
specific specifically particular particularly
""".split())

_NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
    "twelve": "12", "fifteen": "15", "twenty": "20", "thirty": "30", "forty": "40",
    "fifty": "50", "sixty": "60", "hundred": "100", "thousand": "1000",
}


def _subject_words(say: str) -> set[str]:
    """Content words, number words as digits and plurals stemmed, so "fifteen minutes" and
    "15-minute" compare equal and "TTLs" matches "TTL"."""
    out = set()
    for word in re.split(r"[^a-z0-9]+", (say or "").lower()):
        if not word or word in _FRAME:
            continue
        word = _NUMBER_WORDS.get(word, word)
        for suffix in ("ies", "es", "s"):
            if len(word) > 3 and word.endswith(suffix):
                word = word[:-len(suffix)] + ("y" if suffix == "ies" else "")
                break
        if len(word) > 1 and word not in _FRAME:
            out.add(word)
    return out


def rewords(prev_say: str, prev_focus, say: str, asked, similarity=None) -> bool:
    """Is this probe the previous one asked again about the same thing?

    Two conditions, and the confusable pair is always one of them. A confusable pair ALONE is
    not repetition -- measured over the stored sessions it is 42% false positives -- and a
    shared object alone is not either, since "what did you change" then "what was the impact"
    share theirs and are two questions.

    What answers "about the same thing" has two implementations. Word overlap is exact, free
    and always available, and it misses the case where the second probe renames the subject
    ("which parts of the codebase" then "those paths"). `similarity` is the semantic test that
    catches those; it is optional, and when it is absent this degrades to word overlap rather
    than to nothing.
    """
    if not (prev_say and say and prev_focus and asked):
        return False
    both = set(prev_focus) | set(asked)
    if not any(pair <= both for pair in CONFUSABLE):
        return False
    if set(prev_focus) & set(asked):
        return False
    if _subject_words(prev_say) & _subject_words(say):
        return True
    score = similarity(prev_say, say) if similarity else None
    return score is not None and score >= SIMILAR_ENOUGH
