"""The session runner. Plan sections 5.1 and 5.2.1.

The runner owns the loop. It decides when a turn is committed, what to speak, and when to
give up; it calls into stateless per-turn functions and gets a decision back. In phase 2
the same runner owns the microphone, the endpointer and the playback thread -- which is the
whole reason it is shaped this way. If the graph owned the loop, barge-in and the silence
watchdog would have to be retrofitted into a construct that cannot express them.

`session_graph` is deliberately not a graph (section 5.2.1): one schema-constrained call and
a dispatch over pure functions.

The second structural rule is enforced here rather than at the UI: `live_view` is the ONLY
thing a participant may see. Judgement fields -- `ok`, the posterior, guard names -- go to
storage and the report and are never serialised onto the live channel. An interviewee who
can see the agent deciding their answer is weak will change their answer, and the assessment
stops measuring what it claims to (section 12.6.1).
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Awaitable, Callable

from . import (budget, contract, depth_signals, detour as detour_mod, direction, fields, focus,
               guards, intent, result_check, session)
from .history import History
from .provider import Completion, Provider, ProviderError, is_local

# `clarify` deliberately does not consume the follow-up budget (section 6.3), which leaves
# the loop with no way to terminate if the model keeps choosing it. Observed live: two
# clarifies in a row on one question. This is the liveness backstop, not a budget.
#
# Past the limit the runner no longer downgrades silently to `reask`. Re-asking a question
# somebody has just said they do not understand is the least useful thing available, so it
# OFFERS to skip instead, and only auto-skips if the offer is declined and one further
# explanation still does not land (log 8.16).
# Consecutive answers that add no new part before the question is closed. Plan 1c.5's number,
# and its reasoning is about the failure mode rather than conservatism: one no-gain turn
# misfires on a candidate who rambles for a turn and then delivers the result. Measured 14/16
# there, with both errors on the safe side.
STALL_LIMIT = 2

# The longest an OUTCOME turn waits for its answer's extraction (`_extract_first`). Every wait
# in the R5 runs ended inside it (max 2.0 s, 03/12); past it the turn goes on without one.
EXTRACT_FIRST_S = 2.5

CLARIFY_LIMIT = 2
CLARIFY_EXTRA = 1          # further attempts granted when the candidate declines the offer

SKIP_OFFER = ("We've been round this one a couple of times. Would you like to skip it and "
              "move on, or keep going?")
SKIP_DECLINED = "No problem -- let me put it another way."
# No requeue exists -- `_close_question` appends and increments, and nothing revisits. The
# line used to promise "come back if there's time", which the runner cannot honour.
SKIP_ACK = "That one isn't landing, so let's leave it there and move on."

# A candidate buying time ("Let me think this through") is answered without a model call and
# without spending a follow-up; the next utterance answers whatever was last asked. Past the
# limit a hold goes to the model like any answer, so a run of them cannot stall a question.
HOLD_LIMIT = 2
HOLD_ACK = ("Take your time.", "Sure, no rush.")

# Said once per question when the story is a different kind from the one asked for
# (`observe.fits_question`), with the question after it word for word. Off in the product:
# nothing passes `fit_fn`. In a scripted live run the check added about 330 ms to the first long
# answer of each story question, because the one llama-server slot drops the turn prompt's
# cache, and it missed the live answer that prompted it (Duy, 27/11/2026).
REDIRECT = "That example is a different kind from the one I'm after, so let me ask again. %s"
# Below this an answer has no story to judge.
FIT_MIN_WORDS = 15

# Spoken when an `advance` would otherwise say nothing, which is 94% of them across the
# recorded sessions (681 of 724): the contract discards `say` on advance, and the runner's own
# forced advances -- the follow-up cap, the adaptive stop, the regeneration veto -- throw away
# whatever probe the model had written. The candidate answered and heard the next scripted
# question with nothing in between.
#
# Deterministic on purpose, and RE-MEASURED on qwen rather than inherited from llama. Log
# 8.18 dropped the request because llama returned topic labels and bare tokens; qwen fails
# differently and just as hard, on the 10 gold=advance fixtures:
#
#   prompt as shipped ("leave it empty")   0/10 usable -- it writes anyway, 8/10 grading the
#                                          candidate, 7/10 appending a question
#   asked, with exemplars                  10/10 usable and 1 DISTINCT LINE, "Got it." ten
#                                          times: it copies the exemplar, as 7.16 found
#   asked, no exemplars                    10/10 distinct and 10/10 GRADING -- "Great
#                                          example.", "Excellent detail." -- using the exact
#                                          words the instruction forbade
#
# The negative instruction is ignored, which is the documented habit (7.10): this family
# follows concrete positive rules and ignores abstract prohibitions. Variety and neutrality
# are not available together from the model, so Python does it, like SKIP_ACK and CLOSING_ACK.
# Harness: tools/tier1_advance_ack.py.
#
# Every line is deliberately free of judgement. Section 12 treats showing an assessment
# mid-session as a correctness bug, and the model's own discarded openers are exactly that
# ("That's a solid approach --"), which is a second reason they are dropped rather than kept.
#
# The distinction that makes these both warm and neutral: they thank the candidate for the
# ACT of explaining, never for the QUALITY of what they explained. "Thank you for walking me
# through that" is courtesy; "that was thorough" is a verdict they have not been given yet.
# The first draft was "Thanks." / "Okay." / "Got it.", which cleared section 12 by being
# curt -- it read as clipped rather than professional next to a real interviewer.
ADVANCE_ACK = (
    "Thank you for walking me through that.",
    "Thanks, I appreciate you setting that out.",
    "Thank you for that.",
    "Appreciate you talking me through it.",
    "Thanks for taking the time on that one.",
    "Thank you, let's keep going.",
)

# Rec 2, approved: the stop-detector is symmetric. Guard 2 DOWNGRADES an `end` the
# candidate never asked for; this UPGRADES the reverse case -- their own words clearly ask
# to stop and the model chose something else. Observed live: "something's come up and I
# need to stop here" was read as `skip`.
#
# `confirm` is runner-side only and deliberately not a seventh enum value: adding one would
# invalidate the 6-action schema every Tier 1 number was measured on.
CONFIRM_LINE = ("Just to check -- do you want to stop the interview here, "
                "or skip this question and carry on?")
# The line above offers three outcomes, so a bare "yes" against it decides nothing. Rather
# than guess, narrow to a question a bare yes or no can actually answer -- once, and then
# ambiguity carries on. The old parser guessed, and guessed `end` (9.13).
CONFIRM_NARROW = ("Sorry, let me put that more simply -- would you like to stop the "
                  "interview? Yes or no.")

# A candidate question in the middle of an assessable question. It is not an answer, so it
# does not go to the extractor, does not consume a follow-up, and is not scored -- which is
# the whole defect: one was extracted as STAR evidence and closed the question it interrupted.
#
# The line promises nothing. `SKIP_ACK` used to say "come back if there's time" and the runner
# has no requeue, so the same mistake is not made twice here.
#
# It also grades nothing. It opened "Good question." until 02/09, which is an assessment
# delivered mid-session and so a correctness bug by section 12, the same rule that keeps the
# model's own openers out of ADVANCE_ACK. "Noted" is accurate rather than flattering: the
# utterance really is appended to `questions_asked` on this path.
QUESTION_DEFERRED = "Noted -- let's finish this one first."
# Below this, the text before a question is throat-clearing ("Actually, can I ask -") rather
# than an answer, and recording it would put filler in front of the extractor.
ANSWER_PART_MIN_WORDS = 8
# The closing phase. There is no employer behind this interview, and inventing an answer about
# a real workplace would be the one thing a practice interviewer must not do.
# Two corrections on 02/09. It opened "That's a good one to ask.", which section 12 rules
# out for the same reason as above. And it claimed the question goes in the REPORT, which is
# not true: `asked_back` is persisted on the question record in session.json, but
# `report.render` receives `questions_asked` as an integer count and never sees the text. That
# is the `SKIP_ACK` mistake -- a reviewed line promising what the runner does not do -- so the
# claim now matches what actually happens. Rendering it in the report is the better fix and a
# larger change; until then the line does not say it.
#
# It carries no invitation of its own. It used to end "Anything else?", and on the last
# question the closing ack was appended after it: "...Anything else? Thanks -- that's
# everything from me." -- asking for another question and ending the interview in one breath.
QUESTION_NOTED = ("I can't answer for a real employer, so rather than invent something I've "
                  "noted it down with your session.")
# Added only where the phase continues, to a decline and an answer alike.
ANYTHING_ELSE = "Anything else?"
CLOSING_ACK = "Thanks -- that's everything from me."
# Answer to "did you mean A or B?" when both are the candidate's own examples. The second
# clause covers the design question, where naming the assumption IS the answer.
CLARIFY_EITHER = "Your choice -- take whichever you can say most about, and tell me which."


# STAR pacing belongs to the phases that hold a story. Warmup and closing inherited
# `observation_shape: star` by default and were protected only by their probe budgets, so
# the stall counter was closing questions on the absence of parts they were never going to
# contain. Keyed on the phase's declared type now, which is the field that says what the
# phase is for.
STAR_PACED_TYPES = frozenset({"adaptive_discussion"})

# Below this, a question the focus regex cannot name is almost always a bare generic probe
# rather than a substantive one. Measured over two live sessions: every unnameable line worth
# keeping ran 10 words or more ("What was the colleague's reaction when you gave him
# feedback?"), and every generic probe ran 8 or fewer ("What was your approach?", "What
# happened next?"). Terse unnameable lines still go to the repair, which is where a generic
# probe has something to gain.
UNNAMED_FOCUS_MIN_WORDS = 10

# The shortest latest answer after which a repair rewords the fixed line for the story
# (measured in `_repair_speech`).
REWORD_MIN_WORDS = 30


# Retained questions are normally concise. The cap leaves room for a detailed probe, or for
# a two-part one now that compounds are kept, while the focus guard still rejects unsuitable
# lines and the shortening retry remains a deterministic backstop.
#
# The CAP and the PROMPT deliberately differ: the prompt asks for 25 words and the cap
# tolerates 35, so an accepted compound is not sent to the repair by its length alone. It asked for 15 until 31/08, and the gap was measured
# before it was closed: the cap had never fired in production -- median 11 words, p90 16 and a
# longest-ever 22 across 437 stored questions -- so the instruction was what shaped the line,
# and raising it to 25 moved the median one word while DOUBLING the compound rate, 5.2% to
# 10.3%, classification flat. The model spends the extra budget on a second question joined
# with "and". Compound questions are now KEPT rather than trimmed, so the cap is what bounds
# them, and 25 would have rejected 1.9% of untrimmed lines. At 35 it rejects 0.1% -- untrimmed
# lines run median 14, p99 28, max 39 -- so every real two-part question is admitted while a
# runaway line is still bounded. 40 would reject nothing at all and make the cap dead.
#
# The prompt still asks for 25 and that divergence is deliberate: the instruction is what
# shapes the line and the cap only catches outliers. Raising the INSTRUCTION was measured
# separately and doubles the compound rate for one word of median.
MAX_SAY_WORDS = 35


# How long the speech repair may take before the turn stops waiting and speaks the reviewed
# template instead. The repair is the most expensive thing in a turn -- ~686 ms added, measured
# over 765 stored turns -- and this bounds what a candidate can be left waiting for.
#
# Set from the call's own distribution over 114 stored attempts: median 859 ms, p95 1,262,
# max 1,444. There is almost NO tail to cut, so a tighter deadline would not catch stragglers,
# it would only discard repairs that were going to succeed -- 900 ms would lose 22 of them
# against this value's 4. It is a bound for when the GPU is heat-soaked, where 20% swings are
# measured, not a routine saving.
#
# The underlying HTTP call runs in a worker thread and is NOT cancelled by the timeout; the
# generation finishes and its result is discarded. This bounds the candidate's wait, which is
# what it is for, not the machine's work.
REPAIR_GRACE_S = 1.3
# A cloud call adds a network round trip that distribution never had: 1.3 s refused 6 of the 11
# speech calls Gemini Flash-Lite made in the 15/11 runs. Timed on their own the same day (20,
# the runner's prompts): median 1,155 ms, p90 1,742, max 2,190. Past this is the free service's
# tail (8 to 28 s in its gate), which the template is for.
CLOUD_REPAIR_GRACE_S = 2.5


def _raw_say(raw: dict | None) -> str | None:
    """Return the model's speech field without applying guard normalisation."""
    say = raw.get("say") if isinstance(raw, dict) else None
    return say if isinstance(say, str) else None


@dataclass
class Spoken:
    """What the participant is allowed to receive. Nothing else crosses the live channel."""
    text: str
    question_id: str
    question_index: int
    question_total: int
    finished: bool = False
    # Progress AFTER this event. An acknowledgement belongs to the question it closes, so
    # the two cannot be the same field: `_dispatch` closed the question and incremented the
    # index before building this, and the ack went out carrying the NEXT question's identity.
    next_index: int = 0


@dataclass
class TurnOutcome:
    act: str
    spoken: Spoken
    closed_question: bool
    end_session: bool


# Why a question closed. `closed_by` records only `advance`, `skip` or `end`, which collapses
# an answer the model was satisfied with, a question that ran out of turns, one the candidate
# refused, and one the model could not find new words for -- and the report and every pacing
# analysis need to tell those apart. Section 9.9's headline number (11.6% of advances chosen
# by the model) had to be reconstructed by hand from guard strings for exactly this reason.
#
# Derived rather than decided: the guard names already carry it, and the rules that set them
# are mutually exclusive by construction -- each checks `g.act in ("probe", "reask")`, so the
# first to force `advance` stops the rest from firing.
CLOSE_REASONS = (
    ("observations-complete->advance", "evidence_complete"),
    ("no-new-observation->advance", "no_new_evidence"),
    ("regeneration-repeated->advance", "wording_exhausted"),
    ("detour-budget->advance", "detour_budget_spent"),
    ("closing->advance", "closing_complete"),
    ("clarify-limit->auto-skip", "clarification_exhausted"),
    ("skip-offer-accepted", "skip_consented"),
    ("confirmed-skip", "skip_consented"),
    ("confirmed-stop", "ended_early"),
    ("pool-exhausted->advance", "budget_exhausted"),
    ("follow-up-cap->advance", "budget_exhausted"),
)


def close_reason(act: str, applied: list[str]) -> str:
    for name, reason in CLOSE_REASONS:
        if name in applied:
            return reason
    if act == "end":
        return "ended_early"
    # Guard 2c downgrades an ungrounded `skip` to `reask`, so one that survives to here has
    # the refusal in the candidate's own words.
    if act == "skip":
        return "refused"
    return "model_advanced"


def live_view(spoken: Spoken) -> dict:
    return {"say": spoken.text, "question": spoken.question_index,
            "of": spoken.question_total, "next": spoken.next_index,
            "finished": spoken.finished}


class Runner:
    def __init__(self, provider: Provider, plan: dict, state: session.SessionState,
                 pool: int | None = None, pace: bool = True,
                 observe_fn: Callable[[str, str, str], Awaitable] | None = None,
                 max_say_words: int | None = MAX_SAY_WORDS,
                 similarity: Callable[[str, str], float | None] | None = None,
                 detour: list | None = None,
                 fit_fn: Callable[[str, str], Awaitable] | None = None):
        self.max_say_words = max_say_words
        # `observe.fits_question`, supplied by the caller like `observe_fn`; None checks nothing.
        self.fit_fn = fit_fn
        # Stage 5's corpus, or None for the behaviour that shipped before it: note the question
        # and move on. FR-32 asks every subsystem for a kill switch restoring the previous
        # behaviour exactly, and an absent corpus IS that switch -- there is no second path to
        # keep in step, because the decline is the same line it always was.
        self.detour = detour or None
        # `observe_fn` turns one answer into an Observation. Injected rather than imported so
        # the runner keeps no dependency on the Stage 2 extractor, and so a test can drive the
        # stop rule without a model. None disables the adaptive stop and leaves the cap alone,
        # which is what every pre-9.10 harness expects; the entry points supply a real one.
        self.observe_fn = observe_fn
        self.provider = provider
        self.plan = plan
        self.system, self.speech_system = contract.for_plan(plan)
        self.field = plan.get("field", fields.SOFTWARE)
        case = fields.get(self.field).case_follow_up
        self.case_line = case.line if case else focus.DESIGN_FOLLOW_UP
        self.case_covered = case.covered if case else None
        self.state = state
        self.questions = list(session.iter_questions(plan))
        self.history = History()
        self.index = 0
        self.follow_ups_used = 0        # probe and reask together
        self.clarifies_used = 0
        self.clarify_extra = 0
        self.skip_offered = False
        self.design_followed_up = False
        self.holds = 0
        self.fit_checked = False
        # Plan 1c.5's adaptive stop. `seen` is the accumulated situation/action/result triple
        # for the current question; `stalls` counts consecutive answers that added nothing to
        # it. Accumulated in PYTHON from per-answer extractions -- the model is asked what one
        # answer contains, never what the question as a whole is worth (7.10, 7.36).
        self.seen: set[str] = set()
        self.stalls = 0
        self._pending: asyncio.Task | None = None
        # This answer was extracted before its decision, so `_observe_later` skips it.
        self._extracted = False
        self.focus_used: set[str] = set()
        # What the CANDIDATE asked, kept apart from what they answered. Feeds the report and
        # bounds the closing phase; never reaches the extractor or the rubric.
        self.questions_asked: list[str] = []
        self.said_this_question: list[str] = []
        # Semantic probe comparison, supplied by the caller. Defaults to OFF so that nothing
        # reaches for the optional embedding server unless it was asked for: a unit test that
        # depended on a model being loaded would pass or fail by accident. `tools/live_candidate`
        # passes `embed.similarity`, which itself returns None when the model is absent.
        self.similarity = similarity
        # The previous probe on this question and the focus it was charged, for `rewords`.
        self.last_probe: tuple[str, tuple[str, ...]] | None = None
        # Survives a question boundary, unlike `said_this_question`. All four verbatim
        # repeats in 9.7 were on different questions, so a per-question record could not
        # have seen any of them.
        self.said_this_session: list[str] = []
        self.answers_this_question: list[str] = []
        # Set by `submit` and read by `_dispatch`, both within one call. An argument threaded
        # through instead would have to reach every dispatch path, and missing one loses the
        # link silently for that path alone.
        self._audio: str | None = None
        self._heard: str | None = None
        self.awaiting_confirm = False
        self.awaiting_skip_offer = False
        # One narrowing re-ask per confirmation, then ambiguity carries on rather than
        # looping. Reset with each fresh confirmation, not per question.
        self.confirm_narrowed = False
        self.pace = pace
        # No session turn budget. Length follows from the caps; only the overflow reserve is
        # configured, and it scales with the plan so another role or a custom question set
        # needs no re-tuning (log 8.16).
        self.pool = budget.session_pool(len(self.questions)) if pool is None else pool

    # ---------------------------------------------------------------- properties
    @property
    def current(self) -> dict | None:
        return self.questions[self.index] if self.index < len(self.questions) else None

    @property
    def done(self) -> bool:
        return self.index >= len(self.questions) or self.state.status != "running"

    def _spoken(self, text: str, finished: bool = False,
                about: dict | None = None, at: int | None = None) -> Spoken:
        """`about` and `at` name the question this line BELONGS to. They default to the
        current one, which is right for `ask` and wrong for an acknowledgement -- by the time
        `_dispatch` builds one, the question it acknowledges has already been closed."""
        q = self.current if about is None else about
        i = self.index if at is None else at
        return Spoken(text=text,
                      question_id=q["question_id"] if q else "",
                      question_index=min(i + 1, len(self.questions)),
                      question_total=len(self.questions),
                      next_index=min(self.index + 1, len(self.questions)),
                      finished=finished)

    def _star_paced(self, q: dict | None) -> bool:
        """Does 1c.5's situation/action/result stop rule apply to this question?"""
        if not q:
            return False
        return (q.get("type", "adaptive_discussion") in STAR_PACED_TYPES
                and q.get("observation_shape", "star") == "star")

    def leave(self) -> None:
        """The candidate left mid-interview. Needs no model, so it works with the provider gone.

        A question with answers is closed so they can still be scored; one still waiting for its
        first answer was never answered and is not recorded.
        """
        if self.done:
            return
        if self.answers_this_question:
            self._close_question("leave", "left")
        self.state.status = "left"
        self.state.ended_at = session.now()
        session.checkpoint(self.state)

    # ---------------------------------------------------------------- the turn
    async def ask(self) -> Spoken:
        """Open the current question. Refreshes history first if a question just closed."""
        if self.history.stale:
            await self.history.refresh(self.provider)
        q = self.current
        if q is None:
            return self._spoken("That's everything. Thanks for your time.", finished=True)
        return self._spoken(q["question"])

    async def _decide(self, utterance: str, retry_of: list[str],
                      want: str | None = None,
                      too_long: int | None = None) -> tuple[Completion, dict | None]:
        q = self.current
        system = self.system
        if want:
            system += focus.instruction(want, q.get("observation_shape") == "design")
        if too_long:
            # The second retry reason, and deliberately not folded into `retry_of`: that one
            # asks for a DIFFERENT line, this asks for the SAME request in fewer words, and a
            # model told to do both at once does neither (9.52).
            system += ("\n\nYour last question was too long. Ask the same thing again in at "
                       "most %d words. One short question, no preamble." % too_long)
        if retry_of:
            system += ("\n\nYou have already said the following on this question. Say something "
                       "materially different:\n" + "\n".join("- " + s for s in retry_of))
        user = contract.render(q["question"], utterance, self.history.render())
        try:
            out = await self.provider.complete(
                system, user, schema=contract.TURN_SCHEMA, max_tokens=400,
                enum_field="act", enum_values=contract.ACTIONS)
        except ProviderError as e:
            # NFR-6 for a call that never returned: the same path as a malformed reply, one
            # retry and then the scripted line. A cloud vendor's timeout or exhausted rate
            # limit ended a paced interview at turn 15 as a 503 (V1.1_PLAN P1).
            return Completion(text="", error=str(e)), None
        return out, out.json()

    def _distinct_from_asked(self, say: str) -> bool:
        """Does this line ask something nothing already spoken on this question asked?

        Conservative in both directions that matter: no embedding model means False, so the
        caller repairs exactly as before, and a similarity that cannot be computed for one pair
        is treated as a match rather than assumed distinct.
        """
        if not self.similarity:
            return False
        for prior in self.said_this_question:
            score = self.similarity(say, prior)
            if score is None or score >= focus.SIMILAR_ENOUGH:
                return False
        return True

    def _repeats_asked(self, say: str) -> bool:
        """Does this line mean the same as something already spoken on this question?

        For a line that would otherwise be kept, so the default is the reverse of
        `_distinct_from_asked`: without the embedding model, or for a pair it cannot score,
        nothing is a repeat and the line is kept as before.

        Measured on the 84 stored lines that would be kept unnamed with something already said
        on their question (28/11/2026): 0.33 caught 15 of 17 that asked again, among them "How
        did you determine the inconsistency between the two services?" after "...how did you
        identify the inconsistency in its interpretation?", and sent 5 of 57 distinct lines to
        the repair. Masking the story's own words or comparing each part of a two-part line
        did no better.
        """
        if not self.similarity:
            return False
        return any((self.similarity(say, prior) or 0) >= focus.SIMILAR_ENOUGH
                   for prior in self.said_this_question)

    def _repair_grace(self) -> float:
        return REPAIR_GRACE_S if is_local(self.provider) else CLOUD_REPAIR_GRACE_S

    async def _reword_case_line(self, utterance: str) -> tuple[str, dict]:
        """The case follow-up in the model's words for this case, or the reference as written
        when the rewording fails a check. The decision to probe is already final.

        Whether the rewording keeps the field's covered words is recorded, not enforced (Duy
        15/11): the list refused Gemini's "Where would users likely stumble in your pothole
        reporting flow?" and had caught no drift since the prompt was tightened.

        No interview history: with it, both 15/11 junior runs put the candidate's earlier
        project into the case ("...starts to fail in Mockingbird's API?")."""
        reference = self.case_line
        system = focus.CASE_REWORD_SYSTEM % (focus.CASE_REWORD_WORDS, reference)
        user = contract.render(self.current["question"],
                               " ".join(self.answers_this_question + [utterance]))
        attempt: dict = {"trigger": "case_reword", "reference": reference, "say_raw": None,
                         "say": reference, "similarity": None, "anchored": None,
                         "accepted": False, "prompt_tokens": None, "decode_tokens": None,
                         "wall_ms": None}
        try:
            out = await asyncio.wait_for(
                self.provider.complete(system, user, schema=contract.SPEECH_SCHEMA,
                                       max_tokens=100),
                timeout=self._repair_grace())
        except (asyncio.TimeoutError, TimeoutError, ProviderError) as e:
            attempt["rejection"] = "provider-error" if isinstance(e, ProviderError) else "timeout"
            return reference, attempt
        raw_say = _raw_say(out.json())
        say = " ".join(raw_say.split()) if isinstance(raw_say, str) else ""
        score = self.similarity(reference, say) if self.similarity and say else None
        rejection: str | None = None
        if not isinstance(raw_say, str):
            rejection = "invalid"
        elif not say:
            rejection = "empty"
        elif say.count("?") != 1 or not say.endswith("?"):
            rejection = "multi_request"
        elif len(say.split()) > focus.CASE_REWORD_MAX:
            rejection = "over_length"
        elif focus.design_past_premise(say):
            rejection = "past_premise"
        elif say in self.said_this_session:
            rejection = "repeated"
        attempt.update({"say_raw": raw_say, "similarity": None if score is None
                        else round(score, 3),
                        "anchored": focus.asks_for_gap(say, self.case_covered) if say else None,
                        "accepted": rejection is None,
                        "rejection": rejection, "prompt_tokens": out.prompt_tokens,
                        "decode_tokens": out.decode_tokens, "wall_ms": round(out.wall_ms, 1)})
        if rejection is None:
            attempt["say"] = say
            return say, attempt
        return reference, attempt

    async def _repair_speech(self, utterance: str, want: str, rejected: str,
                             trigger: str) -> tuple[str | None, dict, list[str]]:
        """Ask only for replacement speech, then accept it under the existing guards.

        The synthetic decision below is deliberately constructed by the harness. The model
        response cannot carry an action, `ok` judgement or candidate question through this
        boundary, even if a non-conforming provider returns extra JSON properties.
        """
        cap = self.max_say_words
        design = self.current.get("observation_shape") == "design"
        system = self.speech_system
        system += ("\n\nRequired focus: %s. The question must ask only about that."
                   % focus.wording(want, design))
        if cap:
            system += "\nUse at most %d words." % cap
        # Do not quote negative examples here. In the first live run Llama copied the
        # rejected line on two retries and copied a previous session question into an
        # unrelated scenario once. Repetition is cheaper and more reliable to reject below.
        # The fixed line is a positive example: the model rewords it for this story, and it is
        # spoken as written only if this call fails. Story questions only, as measured.
        #
        # Only after an answer long enough to hold the story: the prompt carries the latest
        # answer alone, so after "Hang on, I'll piece that together" the model named a story
        # from another question ("that firmware rollout failure", 28/11). On the 169 stored
        # repair cases, a rewording borrowed words found only in other questions after 12 of
        # 19 answers under 10 words and 20 of 55 under 30, against 0 and 7 without it; from 30
        # words it borrowed no more than the plain repair (30 of 95 against 33).
        reference = (None if design or len(utterance.split()) < REWORD_MIN_WORDS
                     else focus.template(want, set(self.said_this_session)))
        if reference:
            system += "\n" + focus.REPAIR_REWORD % reference

        q = self.current
        user = contract.render(q["question"], utterance, self.history.render())
        grace = self._repair_grace()
        try:
            out = await asyncio.wait_for(
                self.provider.complete(system, user, schema=contract.SPEECH_SCHEMA,
                                       max_tokens=100),
                timeout=grace)
        except (asyncio.TimeoutError, TimeoutError, ProviderError) as e:
            return None, {"trigger": trigger, "say_raw": None, "say": "", "focus": [],
                          "accepted": False,
                          "rejection": "provider-error" if isinstance(e, ProviderError)
                          else "timeout", "guards": [],
                          "prompt_tokens": None, "decode_tokens": None,
                          "wall_ms": round(grace * 1000, 1)}, []
        raw = out.json()
        raw_say = _raw_say(raw)
        valid = isinstance(raw, dict) and isinstance(raw_say, str)
        synthetic = ({"act": "probe", "say": raw_say, "ok": False, "ask": ""}
                     if valid else None)
        checked = guards.apply(
            synthetic, utterance,
            self.said_this_question + ([rejected] if rejected else []))
        got = sorted(focus.classify(checked.say))

        rejection: str | None = None
        if not valid:
            rejection = "invalid"
        elif not raw_say.strip() or not checked.say:
            rejection = "empty"
        # A lead-in before the one question is dropped and the question spoken, as on the
        # decision path. Groq opens repairs with "You mentioned X." (16/11, Duy: "Accept
        # lead-in trims"); refusing those spent the call and spoke a template.
        elif (not guards.one_request(raw_say)
              or ("extra-sentences-dropped" in checked.applied
                  and not guards.lead_in_only(raw_say))):
            rejection = "multi_request"
        elif checked.needs_regeneration or checked.say in self.said_this_session:
            rejection = "repeated"
        elif cap and len(checked.say.split()) > cap:
            rejection = "over_length"
        elif focus.is_form(checked.say):
            rejection = "three_part"
        elif want not in got and not (set(got) - self.focus_used):
            # A FRESH request, not obedience -- the same rule the decision path applies four
            # hundred lines below, and this was stricter than the thing it repairs. Requiring
            # the exact focus cost 12 of 54 off-focus rejections, each a usable question
            # replaced by a canned line: "What was the impact of the resolved issue on your
            # team and the business?" rejected because CONTEXT was requested and it asks
            # OUTCOME. It also explains why CONTEXT repairs fail most -- the model does not
            # write CONTEXT questions, so asking a second time returns another OUTCOME one.
            rejection = "off_focus"

        attempt = {
            "trigger": trigger,
            "reference": reference,
            "say_raw": raw_say,
            "say": checked.say,
            "focus": got,
            "accepted": rejection is None,
            "rejection": rejection,
            "guards": checked.applied,
            "prompt_tokens": out.prompt_tokens,
            "decode_tokens": out.decode_tokens,
            "wall_ms": round(out.wall_ms, 1),
        }
        return (checked.say if rejection is None else None), attempt, checked.applied

    async def _detour_answer(self, utterance: str) -> tuple[str, list[str]]:
        """Answer the candidate's question from the corpus, or decline (stage 5, rec 8).

        What comes back is SPOKEN and nothing else. It never joins `answers_this_question`, so
        it cannot reach the extractor or the rubric, and it never joins the history the turn
        prompt renders -- which is what keeps the detour on its own cache lineage instead of
        making the next turn re-prefill.

        A failure here declines. The corpus is a convenience; an interview that dies because a
        paragraph could not be read would be a considerably worse product than one that says
        it cannot answer.
        """
        if not self.detour:
            return QUESTION_NOTED, ["candidate-question->noted"]
        try:
            got = await detour_mod.answer(self.provider, utterance, self.detour)
        except (ProviderError, ValueError, KeyError, OSError):
            got = None
        if got is None:
            return QUESTION_NOTED, ["candidate-question->noted"]
        said, cite = got
        # The source is recorded rather than spoken. Saying "from the plan for this interview"
        # aloud before every answer reads as a machine reciting its sources, but a reply with
        # no recoverable origin is exactly the unaudited claim this product avoids everywhere
        # else, so it goes on the decision record instead of into the room.
        return said, ["detour-answered", "detour-source:%s" % cite]

    async def _user_questions_turn(self, utterance: str, q: dict) -> TurnOutcome:
        """The closing phase. Produces no score, and with no corpus makes no model call.

        `detour_budget` bounds it, which is the first time that field has had a consumer:
        it was configured on every phase and read by nothing.

        The looser predicate is the right one HERE and nowhere else: they were just asked what
        they would like to know, so there is no answer for a false positive to deflect, and a
        question about this product rather than about the role is still a question.
        """
        if direction.asks_anything(utterance):
            # Onto `questions_asked` and NOT onto `answers_this_question`. The transcript
            # still has the utterance verbatim; what the two lists separate is what the
            # report may treat as an answer.
            self.questions_asked.append(utterance)
            said, applied = await self._detour_answer(utterance)
            if len(self.questions_asked) >= q.get("detour_budget", 0):
                g = guards.Guarded("advance", said + " " + CLOSING_ACK, False, "",
                                   applied + ["detour-budget->advance"])
            else:
                # Without it the room goes quiet on a candidate who was just told to ask.
                g = guards.Guarded("clarify", said + " " + ANYTHING_ELSE, False, "", applied)
            return self._dispatch(g, utterance, Completion(text=""))

        if guards.user_asked_to_stop(utterance):
            self.awaiting_confirm = True
            self.confirm_narrowed = False
            g = guards.Guarded("clarify", CONFIRM_LINE, False, "", ["stop-detected->confirm"])
        elif direction.asks_to_repeat(utterance):
            # Empty say re-speaks the closing question; this used to close the interview.
            g = guards.Guarded("reask", "", False, "", ["closing-repeat->reask"])
        else:
            # Nothing they said reads as a question, so they are done.
            g = guards.Guarded("advance", CLOSING_ACK, False, "", ["closing->advance"])
        self.answers_this_question.append(utterance)
        return self._dispatch(g, utterance, Completion(text=""))

    def _observe_later(self, utterance: str) -> None:
        """Extract this answer's parts off the live path.

        Per ANSWER, not over the accumulated text. Two reasons, and the second is the one that
        matters: a single answer is cheaper to extract, and accumulated extraction fabricates
        a `result` from filler on 8% of answers (9.9), which 1c.5 predicted and which the plan
        says single-answer extraction at 10/10 does not do. Accumulating in Python instead
        keeps the model on the question it is reliable at.

        Fire-and-forget. It is awaited at the start of the next turn, so it runs while the
        candidate is composing their reply -- dead time that costs the turn nothing. NFR-1
        measures the decision path, and this is not on it.
        """
        if self._extracted:
            return
        q = self.current
        # S/A/R questions only. A design answer has no situation, action or result (9.6), so
        # extracting them yields nothing and `stalls` would close the question for a reason
        # that is not true of it. Design pacing is the gap check below plus the cap; a
        # completeness rule for hypotheticals has not been measured and is not invented here.
        if not self.observe_fn or not self._star_paced(q):
            return
        self._pending = asyncio.ensure_future(
            self.observe_fn(q["question_id"], q["question"], utterance))

    async def _settle(self, claims: bool = True) -> None:
        """Fold any finished extraction into the triple. Safe to call at any time. With
        `claims` False, an outcome only claimed is not a result (R5's turn)."""
        task, self._pending = self._pending, None
        if task is None:
            return
        try:
            obs = await task
        except Exception:
            return              # an extraction failure must never end an interview
        gained = {k for k in ("situation", "action", "result") if getattr(obs, k, "")}
        # A `result` that names no change is the scale-and-filler failure of 9.9. Rejecting it
        # here can only cost one more probe; accepting it could end a question with no outcome
        # in it, and 1c.5 asks for the error to fall on the probing side.
        if "result" in gained and not result_check.states_change(obs.result):
            gained.discard("result")
        # "and after that it went well" passes `CHANGE` on "after that", and on an OUTCOME turn
        # it would cancel the follow-up it is owed: the UX script's planted gap, missed only
        # with R5 (field scripts, 09/12).
        if ("result" in gained and not claims
                and depth_signals.only_claimed(obs.result, self.field)):
            gained.discard("result")
        self.stalls = 0 if gained - self.seen else self.stalls + 1
        self.seen |= gained

    async def _extract_first(self, utterance: str) -> None:
        """This answer's extraction folded into `seen` before the decision (R5, V1.3 P2).

        Bounded by `EXTRACT_FIRST_S`. A slower one is left pending and folds at the next turn,
        as `_observe_later`'s would have; either way it is not run twice."""
        q = self.current
        task = asyncio.ensure_future(self.observe_fn(q["question_id"], q["question"], utterance))
        self._extracted = True
        done, _ = await asyncio.wait({task}, timeout=EXTRACT_FIRST_S)
        self._pending = task
        if done:
            await self._settle(claims=False)

    def _next_focus(self, utterance: str) -> str | None:
        q = self.current or {}
        return focus.next_focus(utterance, self.focus_used, q.get("rubric_criteria") or [],
                                q.get("focus_ladder") or [], self.seen,
                                self.answers_this_question, self.field,
                                q.get("observation_shape") == "design")

    async def settle(self) -> None:
        """For a harness that ends the process between turns; the loop does this itself."""
        await self._settle()

    async def submit(self, utterance: str, audio: str | None = None,
                     heard: str | None = None) -> TurnOutcome:
        """One committed utterance in, one decision out. `audio` is the recording it was
        spoken from, already validated by the caller; `heard` is what the recogniser made of it
        before any edit. A typed answer passes None for both."""
        self._audio = audio
        self._heard = heard
        await self._settle()
        self._extracted = False
        q = self.current
        if q is None:
            return TurnOutcome("end", self._spoken("", finished=True), False, True)

        # A confirmation turn is pending: this utterance answers it, and costs no model call.
        if self.awaiting_confirm:
            self.awaiting_confirm = False
            # A bare affirmative decides nothing against CONFIRM_LINE's three options, and
            # only becomes an answer once the question has been narrowed to a two-way one.
            reply = intent.read_control(
                utterance, bare_yes=intent.STOP if self.confirm_narrowed else None)
            if reply == intent.STOP:
                g = guards.Guarded("end", "Of course. We'll stop there.", False, "",
                                   ["confirmed-stop"])
            elif reply == intent.SKIP_QUESTION:
                # The middle option CONFIRM_LINE offers. It had no branch, so a candidate who
                # took the offer was re-asked the question they had just asked to leave.
                g = guards.Guarded("skip", SKIP_ACK, False, "", ["confirmed-skip"])
            elif reply == intent.UNCLEAR and not self.confirm_narrowed:
                self.confirm_narrowed = True
                self.awaiting_confirm = True
                g = guards.Guarded("clarify", CONFIRM_NARROW, False, "",
                                   ["confirm-unclear->narrow"])
            else:
                g = guards.Guarded("reask", "", False, "", ["confirmed-continue"])
            self.answers_this_question.append(utterance)
            return self._dispatch(g, utterance, Completion(text=""))

        # A skip offer is pending: this utterance answers it, and costs no model call.
        if self.awaiting_skip_offer:
            self.awaiting_skip_offer = False
            reply = intent.read_control(utterance, bare_yes=intent.SKIP_QUESTION)
            if reply == intent.STOP:
                # Offered a skip, asked to stop instead. Without this the request is consumed
                # by the offer and the detector never sees it, so it is dropped for a turn.
                self.awaiting_confirm = True
                self.confirm_narrowed = False
                g = guards.Guarded("clarify", CONFIRM_LINE, False, "",
                                   ["stop-in-skip-reply->confirm"])
            elif reply == intent.SKIP_QUESTION:
                g = guards.Guarded("skip", SKIP_ACK, False, "", ["skip-offer-accepted"])
            else:
                self.clarify_extra = CLARIFY_EXTRA
                g = guards.Guarded("clarify", SKIP_DECLINED, False, "",
                                   ["skip-offer-declined"])
            self.answers_this_question.append(utterance)
            return self._dispatch(g, utterance, Completion(text=""))

        # Before the closing phase's own branch, which would read "Let me think" as having no
        # questions and close the interview.
        if self.pace and self.holds < HOLD_LIMIT and direction.is_holding(utterance):
            g = guards.Guarded("clarify", HOLD_ACK[self.holds % len(HOLD_ACK)], False, "",
                               ["holding->wait"])
            self.holds += 1
            return self._dispatch(g, utterance, Completion(text=""))

        # A user-questions phase is the candidate's turn to ask, so it does not go through the
        # turn contract at all: there is no probe to write and nothing to score. The generic
        # loop used to run it, which captured their questions into `ask` and advanced past
        # them. With a corpus it makes one call of its own, on its own prompt (stage 5).
        if q.get("type") == "user_questions":
            return await self._user_questions_turn(utterance, q)

        # Direction of talk, before focus, extraction and budget -- all three of which
        # treated a candidate's question as evidence for the question it interrupted.
        if self.pace and direction.is_candidate_question(utterance):
            self.questions_asked.append(utterance)
            applied = ["candidate-question->defer"]
            # An answer with a question on the end is both things. Keeping only the question
            # threw away the evidence in front of it, which is the direction this check was
            # supposed to protect (9.16).
            answered = direction.answer_part(utterance)
            if len(answered.split()) >= ANSWER_PART_MIN_WORDS:
                self.answers_this_question.append(answered)
                applied.append("answer-part-kept")
            g = guards.Guarded("clarify", QUESTION_DEFERRED, False, "", applied)
            outcome = self._dispatch(g, utterance, Completion(text=""))
            # Kept but never read, the story could not count as complete, so "that's my
            # example" was judged alone and probed (junior script Q10, 07/11/2026).
            if "answer-part-kept" in applied:
                self._observe_later(answered)
            return outcome

        # Pick what to ASK ABOUT before asking. The model still writes the sentence; it no
        # longer chooses the sentence's purpose, which is where the repertoire ran out
        # (log 8.18).
        want = self._next_focus(utterance)
        t0 = time.perf_counter()
        # R5: an outcome in this very answer reaches `seen` only through its extraction, which
        # ran after the decision, so OUTCOME was asked for an outcome just given. On OUTCOME
        # turns whose answer reads as a change (`_settle` drops any other result), extract
        # first and pick again. Beside every decision instead, the one local slot queued it:
        # +1.6 s a story turn. This way +1.2 s median on 5 of 8 OUTCOME turns, and OUTCOME
        # is chosen on 35 of 773 stored decisions (03/12). `wall_ms` includes the wait.
        refocused = None
        if (want == "OUTCOME" and self.observe_fn and self._star_paced(q)
                and result_check.states_change(utterance)):
            await self._extract_first(utterance)
            want = self._next_focus(utterance)
            refocused = "extracted-first" if want == "OUTCOME" else "extracted-first->" + str(want)
        out, raw = await self._decide(utterance, [], want)
        say_raw = _raw_say(raw)
        g = guards.apply(raw, utterance, self.said_this_question)
        if refocused:
            g.applied.append(refocused)

        calls = 1
        speech_attempt: dict | None = None
        say_model: str | None = None
        # The line that TRIPPED guard 3. Without it the retry's `say_raw` overwrites the only
        # record of what was rejected, which is why the false-positive rate above had to be
        # inferred from spoken pairs rather than read off the firings themselves.
        regenerated_from: str | None = None

        # Guard 3 asks for one regeneration with the previous lines fed back. One retry
        # only: a second identical answer is the model's position, not a slip.
        #
        # And it IS the model's position more often than not. Measured over 50 firings, 28%
        # tripped the string test again and 64% were still the same request semantically --
        # "say something materially different" is another instruction this model does not
        # take. So the retry's failure is now acted on rather than discarded: the question
        # has had this probe, and the follow-up is charged and converted (log 8.18).
        # Guard 3 compares CHARACTERS, and short interview questions are mostly scaffolding:
        # "What was the outcome of that approval process?" scores 0.65 against "What was the
        # scale of that?", and "How did you know that?" scores 0.63 against "How did that
        # land?". Of the spoken pairs it would call repeats, the embedding says 57% are
        # different questions. Regeneration is also the most expensive thing in a turn --
        # +1,201 ms against the speech repair's +686, because it is a full decision call --
        # and it succeeds 30% of the time, so an over-firing guard was driving the costliest
        # retry to discard questions that were fine.
        #
        # The character test still gates this; the embedding only vetoes it. Without the model
        # `_distinct_from_asked` returns False and the old behaviour stands.
        if (calls == 1 and g.needs_regeneration and g.say
                and "repeated-say->regenerate" in g.applied
                and "invalid->probe" not in g.applied
                and self._distinct_from_asked(g.say)):
            g.needs_regeneration = False
            g.applied.append("char-repeat->kept-distinct")

        if calls == 1 and g.needs_regeneration:
            first = g.applied
            regenerated_from = say_raw
            out, raw = await self._decide(utterance, self.said_this_question, want)
            say_raw = _raw_say(raw)
            g = guards.apply(raw, utterance, self.said_this_question)
            # The first pass's guard names would otherwise vanish from the record replay
            # depends on (section 8.1).
            g.applied = first + ["regenerated"] + g.applied
            calls = 2
            # Only a REPEAT converts. `needs_regeneration` has two causes and they want
            # opposite handling: an unparseable reply should keep probing with the fallback
            # line (NFR-6 degrades, it does not skip ahead), while a line the model will not
            # vary means this question has had this probe.
            if g.needs_regeneration and "repeated-say->regenerate" in g.applied:
                g.act = "advance"
                g.say = ""
                g.applied.append("regeneration-repeated->advance")

        # 9.52. The one lever that asks the MODEL to fix its line rather than overwriting it.
        # `max_say_words` alone hands an over-length line to the template; this offers one
        # retry first, so a model that can say the same thing shorter keeps its own words.
        #
        # The accept test is strict because spoken text enters `History`, so a nominally
        # speech-only change can alter later decisions. A retry with a DIFFERENT act is
        # refused outright: shortening must not become a route to re-deciding the turn.
        cap = self.max_say_words
        if (cap and calls == 1 and g.act in ("probe", "reask") and g.say
                and len(g.say.split()) > cap):
            out2, raw2 = await self._decide(utterance, [], want, too_long=cap)
            g2 = guards.apply(raw2, utterance, self.said_this_question)
            calls = 2
            if g2.act == g.act and g2.say and len(g2.say.split()) <= cap:
                first = g.applied
                out, g = out2, g2
                say_raw = _raw_say(raw2)
                g.applied = first + ["too-long->shortened"] + g.applied
            else:
                g.applied.append("too-long->retry-failed")

        # Budget backstop. The adaptive rule of section 1c.5 -- stop after two consecutive
        # turns with no new observation -- needs the Stage 2 extractor, so Stage 1 runs the
        # fixed cap alone and the adaptive layer slots in above it.
        # Rec 2's upgrade half. The detector says stop, the model did not: ask, do not guess.
        if g.act != "end" and guards.user_asked_to_stop(utterance):
            self.awaiting_confirm = True
            self.confirm_narrowed = False
            g = guards.Guarded("clarify", CONFIRM_LINE, False, "", ["stop-detected->confirm"])
            self.answers_this_question.append(utterance)
            return self._dispatch(g, utterance, out, say_raw=say_raw,
                                  regenerated_from=regenerated_from)

        # Rec 2's shape, one role later. Guard 2b only ever DOWNGRADES an ungrounded
        # `clarify`; nothing upgraded the reverse case, so a candidate who asked what the
        # question meant got whatever the model had picked instead. Observed live (9.16):
        # "Sorry, do you mean the WordPress site or the booking tool? They're different
        # projects" was answered with a CONTEXT template.
        #
        # `end` and `skip` are excluded because both are grounded in the candidate's own
        # words already, and clarifying over them would ignore what that grounding said.
        # `offers_a_choice` was only ever consulted to pick the REPLY once the turn was
        # already a clarify. As a detector it covers 9 of the 10 gold=clarify fixtures where
        # `asks_what_i_meant` covers 5, and the four it adds are the ones phrased without
        # "do you mean" -- "Quickly meaning what, a few days? A sprint?" (9.42).
        if g.act not in ("clarify", "end", "skip") and (guards.asks_what_i_meant(utterance)
                                                        or guards.offers_a_choice(utterance)):
            # "Did you mean A or B?" and "what does this mean?" want different answers, and
            # `_on_clarify`'s fallback only answers the second. The example is theirs to pick
            # either way, so the honest reply is to say so rather than explain the question.
            g.act = "clarify"
            g.say = ""
            g.applied.append("clarify-detected->clarify")

        # The either/or answer is owed whenever the turn IS a clarify, not only when the
        # harness was the one that routed it there. A captured model-routed clarification
        # otherwise answered "work or open source?" with "tell me more about the context".
        if g.act == "clarify" and guards.offers_a_choice(utterance):
            g.say = CLARIFY_EITHER
            g.applied.append("clarify-either")

        # Clarify past its limit offers an exit rather than repeating the question. The
        # offer costs no model call, exactly like rec 2's confirmation turn.
        if g.act == "clarify" and self.clarifies_used >= CLARIFY_LIMIT + self.clarify_extra:
            if self.skip_offered:
                g = guards.Guarded("skip", SKIP_ACK, False, "",
                                   g.applied + ["clarify-limit->auto-skip"])
            else:
                self.awaiting_skip_offer = True
                self.skip_offered = True
                g = guards.Guarded("clarify", SKIP_OFFER, False, "",
                                   g.applied + ["clarify-limit->skip-offer"])
            self.answers_this_question.append(utterance)
            return self._dispatch(g, utterance, out, say_raw=say_raw,
                                  regenerated_from=regenerated_from)

        # The per-question cap is the primary control and applies to probe and reask alike:
        # Stage 1 charged reask to the allowance without ever checking it against one, so a
        # reask spent a probe's turn for free (log 8.15).
        # Design's displayed cap is a hard pacing contract. Unlike ordinary scored
        # questions, it cannot borrow from the shared reserve: the live control otherwise
        # advertised two follow-ups and asked five.
        hard_cap = q.get("observation_shape") == "design"
        pool_left = 0 if hard_cap else self.pool
        allow = budget.follow_ups_allowed(
            q["probe_budget"], pool_left, self.index, len(self.questions))

        # A story of a different kind from the one asked for is redirected before a follow-up
        # spends a turn on it. Charged to the question's own cap, never the pool. Only the first
        # answer long enough to hold a story is checked: over stored sessions, later answers
        # checked alone flagged 14 replies to follow-ups about a fitting story (27/11/2026).
        if (self.pace and self.fit_fn and not self.fit_checked and self._star_paced(q)
                and q.get("rubric_criteria") and g.act in ("probe", "advance")
                and self.follow_ups_used < allow.cap
                and len(utterance.split()) >= FIT_MIN_WORDS
                and not guards.cannot_answer(utterance) and not focus.is_contentless(utterance)):
            self.fit_checked = True
            calls += 1
            if await self.fit_fn(q["question"], utterance) is False:
                g = guards.Guarded("reask", REDIRECT % q["question"], False, "",
                                   g.applied + ["off-kind->redirect"])
                self.answers_this_question.append(utterance)
                return self._dispatch(g, utterance, out,
                                      wall_ms=(time.perf_counter() - t0) * 1000, calls=calls,
                                      say_raw=say_raw, regenerated_from=regenerated_from)

        if g.act in ("probe", "reask"):
            if self.pace and self.follow_ups_used >= allow.total:
                g.act = "advance"
                g.say = ""
                g.applied.append("follow-up-cap->advance" if hard_cap or allow.overflow
                                 else "pool-exhausted->advance")

        # Plan 1c.5: the observations, not the budget, decide when a question is done.
        # `probe_budget` is demoted to a backstop and still caps the question above this.
        #
        # Measured before building: 74.7% of advances were forced by the cap and only 11.6%
        # chosen, because `ok` judges one reply against a whole-story standard while history
        # withholds the rest of the story, so completeness can never accumulate (9.9). This
        # accumulates it outside the model.
        if (self.pace and g.act in ("probe", "reask") and self.observe_fn
                and self._star_paced(q)):
            if len(self.seen) == 3:
                g.act, g.say = "advance", ""
                g.applied.append("observations-complete->advance")
            elif self.stalls >= STALL_LIMIT:
                g.act, g.say = "advance", ""
                g.applied.append("no-new-observation->advance")

        # A design question that is about to advance with a part missing and budget unspent.
        # The code decides that a follow-up is owed, like the focus rotation. Live, the design
        # question drew zero probes out of three because the answer was long and fluent and
        # `ok` reads fluency as completeness (log 9.7). The field's line is a reference the
        # model rewords for this case; a rewording that fails a check speaks the reference.
        #
        # Charged to the question's own cap and never to the pool: this is a question the
        # plan already budgeted for, not an overrun, and drawing on the shared reserve would
        # let one phase quietly spend another's.
        if (self.pace and g.act == "advance" and not self.design_followed_up
                and (q.get("observation_shape") == "design")
                and self.follow_ups_used < allow.cap
                and focus.design_gap(self.answers_this_question + [utterance],
                                     self.case_covered)):
            self.design_followed_up = True
            g.act = "probe"
            g.say, speech_attempt = await self._reword_case_line(utterance)
            calls += 1
            g.applied += ["design-gap->probe", "case-line->reworded"
                          if speech_attempt["accepted"] else "case-line->reference"]

        # The follow-up floor (review Stage 2, Tier A): what a first answer leaves owed where the
        # model chose to move on from a story question with nothing followed up yet. An advance
        # the code forced is not the model's. Its first `FLOOR_LIVE` request is asked, charged
        # to the question's own cap like the design follow-up, so never the pool and at most
        # once per question. The line is the model's, held to `FLOOR_KEEPS`, or a template.
        floor = None
        if (self.pace and g.act == "advance" and self.follow_ups_used == 0
                and self.follow_ups_used < allow.cap and self._star_paced(q)
                and not any(a.endswith("->advance") for a in g.applied)):
            floor = focus.floor(utterance, q.get("rubric_criteria") or [],
                                self.answers_this_question, self.seen, self.field)
            arm = next((a for a in floor if a in focus.FLOOR_LIVE), None)
            if arm:
                say_model, want, g.act = g.say, arm, "probe"
                repaired, speech_attempt, repair_guards = await self._repair_speech(
                    utterance, arm, "", "floor")
                calls += 1
                if repaired and not focus.classify(repaired) & focus.FLOOR_KEEPS[arm]:
                    speech_attempt.update(accepted=False, rejection="off_floor")
                    repaired = None
                g.applied.append("floor-%s->probe" % arm.lower())
                if repaired:
                    g.say = repaired
                    g.applied += ["floor-line->model"] + repair_guards
                else:
                    g.say = focus.template(arm, set(self.said_this_session))
                    g.applied.append("floor-line->template")

        # A system-design question is hypothetical. Llama sometimes writes a useful probe
        # with a past-experience premise ("How did you handle...?"), which changes what the
        # candidate is being assessed on. Repair only the finite reviewed grammar here,
        # after action and pacing are final but before focus validation. The raw line, model
        # call count, action and budget remain untouched for auditability.
        if (hard_cap and g.act in ("probe", "reask") and g.say
                and focus.design_past_premise(g.say)):
            repaired = focus.rewrite_design_past_premise(g.say)
            repair_ok = bool(
                repaired
                and repaired.count("?") == 1
                and (not self.max_say_words
                     or len(repaired.split()) <= self.max_say_words)
                and repaired not in self.said_this_session
            )
            if repair_ok:
                g.say = repaired
                g.applied.append("hypothetical-tense->rewrite")
            else:
                g.say = (focus.design_template(want, set(self.said_this_session))
                         if want else focus.DESIGN_REASK)
                g.applied.append("hypothetical-tense->template")

        # Empty model speech is repaired late, after action and pacing gates are final. The
        # second call exposes only `say`, so it cannot change the probe decision. Reask keeps
        # its established behaviour: an empty line repeats the scripted question.
        if (want and g.act == "probe" and not g.say and not g.needs_regeneration
                and calls == 1):
            say_model = ""
            repaired, speech_attempt, repair_guards = await self._repair_speech(
                utterance, want, "", "empty")
            calls = 2
            if repaired:
                g.say = repaired
                g.applied += ["empty-say->repaired"] + repair_guards
            else:
                g.applied.append("empty-say->repair-failed")

        # A rejected repair gets the reviewed focus line. It remains visibly
        # harness-authored in both the guard list and the structured attempt diagnostic.
        if (want and g.act == "probe" and not g.say
                and "empty-say->repair-failed" in g.applied):
            template_fn = focus.design_template if hard_cap else focus.template
            g.say = template_fn(want, set(self.said_this_session))
            g.applied.append("empty-say->template")

        asked: list[str] = []
        # Validate what came back against what was asked for, and record the focus either
        # way -- a question must not be able to spend two turns on one request type.
        # The deterministic design line needs no validation or substitution, but it still
        # spends CHALLENGE. Leaving it unrecorded let the very next model turn ask what breaks
        # again while the decision log incorrectly claimed that no focus had been delivered.
        if "design-gap->probe" in g.applied:
            self.focus_used.add("CHALLENGE")
            asked = ["CHALLENGE"]
        elif "empty-say->template" in g.applied:
            self.focus_used.add(want)
            asked = [want]
            say_model = ""
        elif "floor-line->template" in g.applied:
            self.focus_used.add(want)
            asked = [want]
        elif want and g.act in ("probe", "reask") and g.say:
            # The objective is a DISTINCT request, not obedience. If the model ignored the
            # requested focus but asked about some other unused one, that is a good turn and
            # its own wording beats a template -- take it and record what it actually asked.
            # Substituting on strict compliance was measured first and put 70% of lines on
            # ten canned sentences, which trades repetition within a question for the same
            # template across questions (log 8.19).
            classified = focus.classify(g.say)
            fresh = classified - self.focus_used
            # A fresh request can still be too long to speak naturally. The live Llama control
            # produced one 22-word compound request; the cap sent it to a focused template.
            over_cap = bool(self.max_say_words
                            and len(g.say.split()) > self.max_say_words)
            # A three-part question goes the same way: worded again for the one focus asked.
            if focus.is_form(g.say):
                over_cap = True
                g.applied.append("three-part->one")
            if over_cap:
                fresh = set()
            unnamed = (not classified and not over_cap
                       and g.say.count("?") == 1
                       and len(g.say.split()) >= UNNAMED_FOCUS_MIN_WORDS
                       and g.say not in self.said_this_session)
            repeats = unnamed and self._repeats_asked(g.say)
            if fresh:
                got = fresh
                self.focus_used |= fresh
            elif unnamed and not repeats:
                # An empty `fresh` has TWO causes and the code treated them alike. A line that
                # classifies to a SPENT type is the model repeating a request it has already
                # made, and must not stand. A line that classifies to NOTHING is one the regex
                # cannot NAME, which is a different thing from a bad question: over two live
                # sessions, 16 of the 20 discarded lines were single, in-cap, non-repeating
                # questions, among them "What was the colleague's reaction when you gave him
                # feedback?" and a volume-of-alerts question that IS about scale and simply
                # misses CONTEXT's wording. Guard 3 only compares letters, so a line that asks
                # the same thing in new words is caught by `_repeats_asked` instead.
                #
                # Keep the model's words and charge the REQUESTED focus, so the ladder still
                # advances and the turn cannot silently ask the same kind of thing twice.
                got = {want}
                self.focus_used.add(want)
                g.applied.append("unnamed-focus->kept")
            elif (classified and not over_cap and g.say.count("?") == 1
                  and self._distinct_from_asked(g.say)):
                # The remaining `fresh`-empty case: the line classifies, but only to focuses
                # already spent on this question. Rotation rejects it, and rotation is a PROXY
                # for "do not ask the same thing twice" -- the label, not the question. Of 38
                # such repairs across the stored sessions, 11 were asking something genuinely
                # different from anything already said ("How did you know that approach would
                # work for the price data?" at 0.18 similarity, after a MEASURE line about
                # queue thresholds). Those were replaced by a repair that usually fails and
                # then a template, so a specific question became a canned one and cost ~785 ms.
                #
                # The proxy is only overridden where the direct test is available and passes.
                # `_distinct_from_asked` returns False without the embedding model, so this
                # degrades to the old behaviour rather than to a weaker rule. The rotation
                # invariant survives on its own terms: the three reworded REASON lines its test
                # is built from pair at 0.37-0.61, well above the threshold, and stay rejected.
                got = classified
                g.applied.append("spent-focus->kept-distinct")
            else:
                if repeats:
                    g.applied.append("unnamed-focus->repeats")
                say_model = g.say
                repaired = None
                if g.act == "probe" and calls == 1:
                    repaired, speech_attempt, repair_guards = await self._repair_speech(
                        utterance, want, g.say, "repeated" if repeats else "off_focus")
                    calls = 2
                    if repaired:
                        g.say = repaired
                        g.applied += ["off-focus->repaired"] + repair_guards
                    else:
                        g.applied.append("off-focus->repair-failed")
                if not repaired:
                    template_fn = focus.design_template if hard_cap else focus.template
                    g.say = template_fn(want, set(self.said_this_session))
                    g.applied.append("off-focus->%s" % want.lower())
                # A repair may now come back on a DIFFERENT but unspent focus, so charge what
                # the line actually asks rather than what was requested. Charging `want` for a
                # line that asks something else is how the rotation loses track of what the
                # question has covered, and it is the template -- not the repair -- that is
                # genuinely the requested focus.
                repaired_fresh = (focus.classify(g.say) - self.focus_used) if repaired else set()
                got = repaired_fresh or {want}
                self.focus_used |= got
            asked = sorted(got)

        # Rotation stops a focus being spent twice; it cannot stop two DIFFERENT focuses being
        # rendered as the same question. Checked here rather than before the pool draw because
        # the charged focus is the one that matters and it is not settled until now: the
        # unnamed-kept path charges the requested focus for a line that classifies to nothing,
        # so classifying the text again would miss exactly the lines this catches.
        if (g.act in ("probe", "reask") and g.say and self.last_probe
                and focus.rewords(self.last_probe[0], self.last_probe[1], g.say, asked,
                                  self.similarity)):
            g.act, g.say, asked = "advance", "", []
            g.applied.append("redundant-probe->advance")
        elif g.act in ("probe", "reask") and g.say and asked:
            self.last_probe = (g.say, tuple(asked))

        # Charge the reserve only once the follow-up is certain to be dispatched: pacing and
        # `redundant-probe` above can both turn it into an advance, and a turn that asks nothing
        # must not spend reserve. A design follow-up never reaches here over its cap.
        if g.act in ("probe", "reask") and self.follow_ups_used >= allow.cap:
            self.pool -= 1
            g.applied.append("pool-draw(%d left)" % self.pool)

        self.answers_this_question.append(utterance)
        outcome = self._dispatch(g, utterance, out,
                                 wall_ms=(time.perf_counter() - t0) * 1000, calls=calls,
                                 want=want, asked=asked, say_model=say_model,
                                 say_raw=say_raw, speech_attempt=speech_attempt,
                                 regenerated_from=regenerated_from, floor=floor)
        if not outcome.closed_question:
            self._observe_later(utterance)
        return outcome

    # ---------------------------------------------------------------- dispatch
    def _dispatch(self, g: guards.Guarded, utterance: str, out: Completion,
                  wall_ms: float | None = None, calls: int = 1,
                  want: str | None = None,
                  asked: list[str] | None = None,
                  say_model: str | None = None,
                  say_raw: str | None = None,
                  speech_attempt: dict | None = None,
                  regenerated_from: str | None = None,
                  floor: list[str] | None = None) -> TurnOutcome:
        q = self.current
        # Captured before any handler runs: `_close_question` moves the index, and the line
        # this returns belongs to the question being closed, not to the one after it.
        event_index = self.index
        handler: Callable[[guards.Guarded], tuple[str, bool, bool]] = {
            "advance": self._on_advance,
            "probe": self._on_probe,
            "reask": self._on_reask,
            "clarify": self._on_clarify,
            "skip": self._on_skip,
            "end": self._on_end,
        }[g.act]
        text, closed, ended = handler(g)

        self.state.turns.append(session.Turn(
            index=len(self.state.turns), phase=q["phase"], question_id=q["question_id"],
            question=q["question"], utterance=utterance, act=g.act, say=text,
            ok=g.ok, ask=g.ask, guards=g.applied, audio=self._audio, heard=self._heard))

        session.append_decision(self.state, {
            "turn": len(self.state.turns) - 1,
            "question_id": q["question_id"],
            "utterance": utterance,
            "act": g.act, "say": text, "ok": g.ok, "ask": g.ask,
            "guards": g.applied,
            "close_reason": close_reason(g.act, g.applied) if closed else None,
            "focus_asked": want,
            "focus_got": asked or [],
            # The model's own line where a guard replaced it. Without this the record cannot
            # say what the model WANTED to ask, so a substitution rate would have no
            # diagnosis attached.
            "say_model": say_model,
            # Exact speech field from the model decision that fed the final guard pass.
            # Unlike `say_model`, this is present even when a non-focus guard rewrites or
            # drops the line. Deterministic turns make no model call and record null.
            "say_raw": say_raw,
            # The line guard 3 rejected as a repeat, before the retry replaced it.
            "regenerated_from": regenerated_from,
            # A bounded second call that was allowed to supply speech only. Rejected output
            # and its precise reason remain available instead of disappearing behind the
            # focused template used as the final fallback.
            "speech_attempt": speech_attempt,
            # What the follow-up floor named on this turn, in order; [] considered and nothing
            # owed, null not considered. A `floor-*->probe` guard says it was asked. Runs from
            # 742e90a saved this as `floor_shadow`.
            "floor": floor,
            "follow_ups_used": self.follow_ups_used,
            "pool_left": self.pool,
            # Logged every turn, never branched on. The threshold gets set from real data
            # once enough turns exist; criterion fixed in advance at >=60% of errors caught
            # while firing on <20% of turns (log 7.3).
            "posterior": out.posterior,
            # Why the posterior is empty when the provider returns no logprobs, so an empty
            # one from a cloud model is not mistaken for a parsing failure.
            "posterior_note": getattr(out, "posterior_note", "") or None,
            "provider_error": getattr(out, "error", "") or None,
            "cost_usd": getattr(out, "cost_usd", None),
            "reasoning_tokens": getattr(out, "reasoning_tokens", 0),
            "prompt_tokens": out.prompt_tokens,
            "decode_tokens": out.decode_tokens,
            # Both calls, when there were two: a regenerated turn spent two decodes and was
            # recorded as one, which biased every latency figure in section 8.17 low.
            "wall_ms": round(out.wall_ms if wall_ms is None else wall_ms, 1),
            "model_calls": calls,
            "prompt": contract.render(q["question"], utterance, self.history.render()),
            "at": session.now(),
        })

        if closed:
            self._close_question(g.act, close_reason(g.act, g.applied))
        if ended:
            self.state.status = "ended_early"
            self.state.ended_at = session.now()
        elif self.done:
            self.state.status = "complete"
            self.state.ended_at = session.now()
        session.checkpoint(self.state)

        return TurnOutcome(g.act,
                           self._spoken(text, finished=ended or self.done,
                                        about=q, at=event_index),
                           closed, ended)

    def _on_advance(self, g):
        # Rotated by questions closed so far, so a session never repeats one twice running and
        # the sequence stays reproducible for a replay.
        say = g.say or ADVANCE_ACK[len(self.state.questions) % len(ADVANCE_ACK)]
        return say, True, False
    def _on_skip(self, g):    return g.say or "Understood, let's move on.", True, False
    def _on_end(self, g):     return g.say or "Of course. We'll stop there.", True, True

    def _on_probe(self, g):
        self.follow_ups_used += 1
        say = g.say or "Could you say a bit more about that?"
        self.said_this_question.append(say)
        self.said_this_session.append(say)
        return say, False, False

    def _on_reask(self, g):
        self.follow_ups_used += 1
        # The literal question is re-spoken only if `say` came back empty (section 6.3).
        say = g.say or self.current["question"]
        self.said_this_question.append(say)
        self.said_this_session.append(say)
        return say, False, False

    def _on_clarify(self, g):
        # Does not consume the follow-up budget: they asked what the question means, which
        # is not a failure to answer it. CLARIFY_LIMIT stops that being unbounded.
        #
        # A runner-side offer or confirmation is not a clarification of the question, so it
        # does not count against the limit that produced it.
        # Three runner-side lines ride on `clarify` without being an explanation of the
        # question, so none of them counts against the limit that produced them. The
        # decline in particular: it exists to GRANT another attempt, and counting it spends
        # the very attempt it grants -- measured live, the candidate said "keep going" and
        # was auto-skipped one turn later (log 8.16).
        if not any(x in g.applied for x in ("stop-detected->confirm",
                                            "confirm-unclear->narrow",
                                            "stop-in-skip-reply->confirm",
                                            "candidate-question->defer",
                                            "candidate-question->noted",
                                            "clarify-limit->skip-offer",
                                            "skip-offer-declined",
                                            "holding->wait")):
            self.clarifies_used += 1
        say = g.say or "It just means a specific example from your own experience."
        self.said_this_question.append(say)
        self.said_this_session.append(say)
        return say, False, False

    # ---------------------------------------------------------------- boundaries
    def _close_question(self, act: str, reason: str = "model_advanced") -> None:
        q = self.current
        self.state.questions.append(session.QuestionState(
            phase=q["phase"], question_id=q["question_id"], question=q["question"],
            probes_used=self.follow_ups_used, answers=list(self.answers_this_question),
            asked_back=list(self.questions_asked), closed_by=act, closed_because=reason))
        self.history.close_question(q["question"], self.answers_this_question)
        self.index += 1
        self.follow_ups_used = 0
        self.clarifies_used = 0
        self.clarify_extra = 0
        self.holds = 0
        self.fit_checked = False
        self.skip_offered = False
        self.awaiting_skip_offer = False
        self.confirm_narrowed = False
        self.design_followed_up = False
        self.seen = set()
        self.stalls = 0
        self._pending = None
        self.focus_used = set()
        self.questions_asked = []
        self.said_this_question = []
        self.last_probe = None
        self.answers_this_question = []
