"""Which way is this utterance pointing? Log section 9.15.

The runner has no notion of an utterance's ROLE, so a candidate's questions were extracted as
STAR evidence for a scored question, consumed its follow-up budget, and then reappeared in
the closing phase where they were captured into `ask` and advanced past unanswered. One
defect, three consequences: wrong evidence, a wasted budget, and a candidate whose questions
went nowhere.

The obvious test -- "does it contain a question mark" -- does not work, and the corpus says
so plainly. Of 21 distinct non-closing utterances containing one, most are answers:

    "Um, I guess maybe when we picked React over Vue?"        hedged answer
    "Of the codebase? Around eighty thousand lines of Go"     self-addressed, then answers
    "Maybe you'd keep a couple of smaller windows?"           design answer, generic "you"
    "Sorry, do you mean something that failed technically"    clarification, already handled

and the one that did the damage has no question mark at all:

    "Two. First, what the on-call rota actually looks like here - not the policy, the
     reality of how often someone gets woken. And second, the ledger work"

So the signal is not interrogative form. What separates the real ones is that they ask about
the HIRING CONTEXT -- this team, this role, what the first months look like, who would review
my code -- rather than about the candidate's own past or the design task in front of them.

That is a narrower and more concrete test than "is this a question", which is what section
7.36 asks for. Whether it actually separates is measured by `tools/tier2_direction.py`, and
section 9.6's rule applies: if it fires on both classes it does not ship, however reasonable
it sounds.
"""

from __future__ import annotations

import re

from . import intent

_SENTENCE = re.compile(r"[^.!?]+[.!?]?")
CLOSING_QUOTES = ("\"", "'", "”", "’")

# Asking about the place they would be working. Present or future, and about the interviewer's
# side of the table rather than the candidate's history.
HIRING_CONTEXT = re.compile(
    r"\b(?:"
    # `here` only in a work collocation. Bare, it collides with "stop here" (9.16).
    r"(?:work|working|works|look|looks|looked|like|regularly|do it|done|things) here|"
    r"this team|your team|the team|your company|the company|"
    r"the role|this role|the job|joining|join|onboard\w*|"
    r"first (?:three|3|six|6|few) months|first month|day one|"
    r"would i be|will i be|i'd be|id be|i would be|am i going to be|"
    r"someone at my level|my code|my work|"
    r"who else|anyone i|someone i'd|someone id"
    r")\b", re.I)

# The candidate flagging that they are about to ask, which is how the un-punctuated ones
# announce themselves: "Two. First, ..." / "One -- who else could ...".
ENUMERATED = re.compile(
    r"^\s*(?:i have\s+)?(?:a couple|one|two|three|1|2|3)\b[\s.,:;)–—-]*"
    r"(?:questions?|things?)?[\s.,:;)–—-]*", re.I)

# Their own past, or the hypothetical they were handed. Both are answers however they are
# punctuated, and both are common carriers of a stray question mark. The auxiliary group is
# not optional detail: without it "I've spent four years on systems where correctness
# matters" read as narrative-free and was flagged as an enquiry.
NARRATIVE = re.compile(
    r"\b(?:i|we)\s*(?:'|’)?\s*(?:ve|d|m|have|had|was|were|am|are)?\s*"
    r"(?:did|was|were|had|built|wrote|ran|used|shipped|chose|picked|"
    r"decided|made|took|found|got|spent|started|moved|added|fixed|worked|been|"
    r"haven'?t|hadn'?t|didn'?t|don'?t have)\b", re.I)

# An ordinal opening the enumerated form: "Two. FIRST, what the on-call rota ...".
ORDINAL = re.compile(r"^\s*(?:first|second|third|1st|2nd|3rd|one|two)\b[\s.,:;)–—-]*",
                     re.I)
# An actual interrogative. Required when nothing in the utterance is punctuated as a
# question, because the enumerated opener alone also fits "Two things. I've spent four
# years ...", which is an answer to what drew them to the role.
WH_ASK = re.compile(r"^(?:what|who|whose|how|why|when|where|which|whether|"
                    r"is there|are there|would|will|do you|does|can you|could you)\b", re.I)

# Asking what the QUESTION means. A different role with its own handler already.
CLARIFYING = re.compile(
    r"\b(?:do you mean|what do you mean|which do you mean|as in|what counts as|"
    r"say that again|could you repeat|do you want me to|shall i|should i|"
    r"can we move on|keep going on)\b", re.I)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.findall(text or "") if s.strip()]


def answer_part(utterance: str) -> str:
    """The answer that comes BEFORE a trailing question, if there is one.

    A candidate answers and then asks, in one breath. Found live: "I've probably picked up
    some bad habits and I wouldn't know. Nobody's ever told me my code is wrong, they just
    merge it. And is there someone who'd be reviewing my code regularly here?" -- routed
    whole to the question handler, so the two sentences of real evidence were discarded.

    Empty when the utterance opens on a question, and empty when nothing is punctuated as
    one: an announced question ("Two. First, what the on-call rota ...") has no answer in
    front of it, and returning the whole utterance there would score a question as an answer.

    A question mark straight before a closing quote is one they are reporting, not asking.
    Found sitting the junior script: "...so "how am I scored?" came back as a refusal. I fixed
    all four, it passed nine out of nine live checks ..." lost everything after the quote, the
    result included, and the interviewer then probed for what it had been told. Cutting at the
    hiring-context question instead was tried and kept the first of two enumerated questions
    ("Two. How many people could review a change ...? And ...") as an answer. The text is
    sliced, not re-joined, because the splitter breaks inside the quote.
    """
    text = utterance or ""
    spans = [m for m in _SENTENCE.finditer(text) if m.group().strip()]
    asking = [m for m in spans if m.group().endswith("?")]
    if not asking:
        return ""
    theirs = [m for m in asking if text[m.end():m.end() + 1] not in CLOSING_QUOTES]
    return text[:(theirs or asking)[0].start()].strip()


def is_candidate_question(utterance: str) -> bool:
    """Is this the candidate asking the INTERVIEWER about the role, rather than answering?

    Deliberately conservative. A false positive deflects a genuine answer with "let me come
    back to that", which is the worse error: it discards evidence and confuses the candidate,
    where a false negative only reproduces today's behaviour.
    """
    text = utterance or ""
    if CLARIFYING.search(text):
        return False
    # A request to stop is a control utterance, not an enquiry about the job, and it outranks
    # this check. Found live: "do we have to stop here?" matched on the bare `here` in
    # HIRING_CONTEXT and was answered "Good question. Let's finish this one first." -- the
    # candidate was not wrongly stopped, but they were talked over, which is its own harm.
    if intent.asked_to_stop(text):
        return False

    parts = sentences(text)
    if not parts:
        return False

    asking = [s for s in parts if s.rstrip().endswith("?")]
    if asking:
        # The hiring-context marker has to sit in the ASKING part, not anywhere in the
        # utterance. An answer that mentions the team in passing and ends on a hedged
        # question mark is still an answer.
        scope = " ".join(asking)
    else:
        # Nothing is punctuated as a question. The only way in is the announced form, and it
        # has to be followed by a real interrogative -- "Two. First, what the on-call rota
        # actually looks like here" is one, "Two things. I've spent four years" is not.
        m = ENUMERATED.match(text)
        if not m:
            return False
        scope = ORDINAL.sub("", text[m.end():], count=1).lstrip()
        if not WH_ASK.match(scope):
            return False

    if not HIRING_CONTEXT.search(scope):
        return False

    # Narrative in the asking part means they are recounting, not enquiring.
    return not NARRATIVE.search(scope)


def asks_anything(utterance: str) -> bool:
    """Any question at all, for the phase whose whole purpose is the candidate asking.

    `is_candidate_question` is conservative on purpose, and the reason it gives is that a false
    positive mid-interview deflects a real answer. Inside a `user_questions` phase there is no
    answer to deflect: they have just been asked what they would like to know, so a question
    mark is an enquiry and does not have to prove it by naming the team or the role.

    That mattered the moment the phase could answer from documents (stage 5). "How do I delete
    this afterwards?" carries no hiring-context marker, so the strict predicate read it as the
    candidate being finished and the interview thanked them and closed.

    Still not a question: a request to stop, which is a control utterance, and a request to
    repeat, which is about the interview's own last line rather than anything they want to know.

    Spoken questions often come back from the recogniser with no question mark, and an
    indirect one never has it. All three spoken closings stored by 28/11 asked something ("I'd
    ask how the team balances product deadlines with technical debt work...") and were thanked
    and closed; all 15 typed ones were read correctly with or without this.

    Not the rest of CLARIFYING (1.2.3): mid-interview "should I" asks how to answer, but here it
    asks about the job, and "What should I do if a patient starts going downhill?" was thanked
    and closed.
    """
    text = utterance or ""
    if asks_to_repeat(text) or _MOVING_ON.search(text) or intent.asked_to_stop(text):
        return False
    parts = sentences(text)
    return (any(s.rstrip().endswith("?") for s in parts) or bool(_INDIRECT_ASK.search(text))
            or any(_SPOKEN_ASK.match(s.strip()) for s in parts))


def asks_to_repeat(utterance: str) -> bool:
    """The closing's own line again, please: "Sorry, could you say that again?"."""
    return bool(_REPEAT.search(utterance or ""))


# The closing's share of CLARIFYING: the interviewer's line again, or moving on.
_REPEAT = re.compile(r"\b(?:do you mean|say that again|(?:could|can) you repeat)\b", re.I)
_MOVING_ON = re.compile(r"\b(?:can we move on|keep going on)\b", re.I)


# "I asked how": the recogniser's "I'd ask how" in one of those closings.
_INDIRECT_ASK = re.compile(
    r"\bi(?:'d| would)(?: also)? (?:like to |love to |want to )?(?:ask|know)\b|"
    r"\bi (?:was|am|'m) (?:wondering|curious)\b|\bi(?:'d| would) be (?:interested|curious)\b|"
    r"\bmy (?:first |main |only |other )?question (?:is|would be)\b|"
    r"\bi asked (?:how|what|whether|if|why|when|who|which) you\b", re.I)
# A sentence that opens as a question, punctuated or not; "What a great chat" does not ask.
_SPOKEN_ASK = re.compile(
    r"^(?:and |so |also )?(?:what (?!a\b|an\b)|how (?!nice|great|lovely|kind|cool)|who |why |"
    r"when |where |which |is there |are there |do you |does |can you |could you |"
    r"will i |would i |should i |shall i |how's |what's )", re.I)


# Buying time before answering (live interview, 27/11/2026). "Yeah, I'll think this through
# carefully." was taken as the design answer, drew a follow-up, and the next hold spent the
# question's budget before the design was ever given. Every clause has to be filler, an
# acknowledgement, a request for a moment, or a promise of the answer. A promise may point back
# at the question ("that", "this") but never names a thing of its own, so "I'll put a cache in
# front" is an answer. Any manner adverb may follow ("Hang on, I'll pull that together plainly",
# 28/11). Holds the recogniser garbled are read too (03/12): an unknown verb in a promise's shape,
# grounding that points back at what was said, a pointer at part of the question, and a trailing
# fragment that points back, and a promise the recogniser put in the past (08/12). Over the stored
# sessions it fires on 17 of 427 distinct answers, all of them holds from the live interviews of
# 27/11, 28/11 and 08/12, and on none of the 163 result gold answers, the 925 practice answers or
# the 60 scripted ones.
HOLD_MAX_WORDS = 16

_HOLD_FILLER = re.compile(r"^(?:ok(?:ay)?|right|sure|yeah|yes|yep|great|good|so|well|hmm+|um+|"
                          r"uh+|ah|oh|alright|all right|cool|fine|you know)$")
_HOLD_ACK = re.compile(r"^(?:that'?s an? |what an? |oh )?(?:good|great|fair|interesting|tough|"
                       r"nice|big|tricky|hard) (?:question|one|point|catch|twist|ask)$")
_TIME = r"(?:sec|second|moment|minute|tick|bit)"
_HOLD_WAIT = re.compile(
    r"^(?:just )?(?:give me|gimme)(?: a| one)? %s$|" % _TIME
    + r"^(?:just )?(?:one|a) %s$|" % _TIME
    + r"^(?:bear with me|hold on|hang on)(?: a %s)?$|" % _TIME
    + r"^(?:just |still )?(?:thinking|i'?m (?:just |still )?thinking)(?: about (?:it|that|this))?$")
# "spill": the recogniser's "spell" in that interview.
_PROMISE_VERBS = frozenset("""
    think see consider recall remember gather collect organise organize line lay set put pull
    wind make spell spill walk talk explain clarify start frame unpack sort figure map sketch
    structure take get go break tidy sum piece run answer work tell give describe cover pick
    choose find try jump dig step back have double check recheck confirm verify
""".split())
_HOLD_PROMISE = re.compile(
    r"^(?:(?:ok(?:ay)?|right|sure|yeah|so|well|great|good|now|and|but|just|actually|first|"
    r"alright) )*"
    r"(?:let me|lemme|let'?s|i'?ll|i will|i'?m going to|i am going to|i'?m gonna|i want to|"
    r"i'?d like to|i need to|allow me to|(?:can|could|may) i|mind if i) (?:just |quickly )?"
    r"(?:%s)\b(.*)$" % "|".join(sorted(_PROMISE_VERBS)))
_HOLD_TAIL = frozenset("""
    that this it them those these you me my thoughts thought a an the one moment minute second
    sec bit little through out up over together down in into on about for with of to by from so
    then now first again properly carefully precisely quickly briefly clearly clearer more
    concretely specifically straight right part story answer order example question how where
    start beginning best way sense step steps quick sure i explain say put describe phrase word
    think i'm im here precise accurate exact exactly correct check twice sequence timeline
    details thread
""".split())
# Nouns that end like an adverb: "Let me explain the anomaly" names a thing.
_LY_NOUNS = frozenset("anomaly assembly family supply reply rally ally july italy monopoly".split())
# "Third one, let me line that up": a pointer at part of the question names nothing, but like
# filler it cannot make a hold alone ("The second one." answers "which did you pick?").
_HOLD_POINTER = re.compile(r"^(?:the |my |for the |on the )?(?:first|second|third|fourth|fifth|"
                           r"last|next|other|final) (?:one|part|question|point|bit)$")
# "Now learn it up carefully" for "Now line it up carefully". An unknown verb counts only in that
# shape and after an opener: "Wrote it up carefully." and "Back it up." are answers.
_HOLD_OPENERS = frozenset("ok okay right sure yeah so well great good now and but just actually "
                          "first alright hmm um uh".split())
_HOLD_PARTICLES = frozenset("up out together through down".split())
# "You know, and I lined that up cleanly." for "Let me line that up cleanly" (live, 08/12): a
# promise verb in the past after an opener and "I", ending on how it will be said. Adverbs of
# doing ("properly", "carefully") are left out: "So I sorted that out properly." is an answer.
_HOLD_HOW = frozenset("cleanly clearly plainly precisely logically briefly concisely".split())
_SUBJECTS = frozenset("i we they he she you it someone everyone nobody people users".split())
# "Moods ground that in the behaviors I heard" for "Let me ground that in ...": the tail points
# back at what the interviewer said. One unknown word may stand in for the garbled opener.
_HOLD_GROUND = re.compile(
    r"^(?:(\w+) )?(?:let me |lemme |i'?ll |let'?s )?(?:ground|anchor|tie|base|root|link|connect|"
    r"relate|match) (?:it|that|this) (?:in|on|to|against|with) (?:what|the \w+(?: \w+)?) "
    r"(?:i|you) (?:heard|said|described|mentioned|gave|shared|asked|outlined|listed)$")
# After a promise, a fragment pointing back: "Let me line that up. Fully with what we were
# tracking."
_HOLD_TRAIL = re.compile(
    r"^(?:\w+ly )?(?:with|against|to|in|on) what (?:i|we|you) (?:was |were |am |are )?"
    r"(?:\w+ing|said|heard|saw|tracked|measured|described|mentioned)$")


def _hold_tail_word(word: str) -> bool:
    return word in _HOLD_TAIL or (len(word) > 4 and word.endswith("ly") and word not in _LY_NOUNS)


def _hold_clause(clause: str) -> bool:
    if _HOLD_FILLER.match(clause) or _HOLD_ACK.match(clause) or _HOLD_WAIT.match(clause):
        return True
    m = _HOLD_PROMISE.match(clause)
    return bool(m) and all(_hold_tail_word(w) for w in re.findall(r"[a-z']+", m.group(1)))


def _after_opener(clause: str) -> list[str] | None:
    """The clause's words after its openers, or None when it has no opener."""
    words = clause.split()
    lead = 0
    while lead < len(words) and words[lead] in _HOLD_OPENERS:
        lead += 1
    return words[lead:] if lead else None


def _hold_garbled(clause: str) -> bool:
    rest = _after_opener(clause)
    if not rest or len(rest) < 3 or rest[1] not in ("it", "that", "this") \
            or rest[2] not in _HOLD_PARTICLES:
        return False
    verb = rest[0]
    return (not verb.endswith("ed") and verb not in _SUBJECTS and len(verb) <= 7
            and all(_hold_tail_word(w) for w in rest[3:]))


def _hold_past(clause: str) -> bool:
    rest = _after_opener(clause)
    if not rest or len(rest) != 5 or rest[0] != "i" or rest[2] not in ("it", "that", "this") \
            or rest[3] not in _HOLD_PARTICLES or rest[4] not in _HOLD_HOW:
        return False
    verb = rest[1]
    # lined -> line, sorted -> sort, mapped -> map
    return verb.endswith("ed") and bool({verb[:-1], verb[:-2], verb[:-3]} & _PROMISE_VERBS)


def _hold_ground(clause: str) -> bool:
    m = _HOLD_GROUND.match(clause)
    lead = m and m.group(1)
    return bool(m) and not (lead and (lead in _SUBJECTS or lead.endswith("ed")))


def is_holding(utterance: str) -> bool:
    """Only buying time: "Let me think", "Right, I'll make that clearer", "Give me a second"."""
    text = (utterance or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    if not text.split() or len(text.split()) > HOLD_MAX_WORDS:
        return False
    clauses = [re.sub(r"\s+", " ", c).strip(" '\"-")
               for c in re.split(r"[,.;:!?\u2013\u2014]+|\s-\s", text)]
    held = promised = False
    for c in (c for c in clauses if c):
        if _HOLD_FILLER.match(c) or _HOLD_POINTER.match(c):
            continue
        if _hold_clause(c):
            promise = bool(_HOLD_PROMISE.match(c))
        elif _hold_garbled(c) or _hold_ground(c) or _hold_past(c):
            promise = True
        elif promised and _HOLD_TRAIL.match(c):
            continue
        else:
            return False
        held, promised = True, promised or promise
    # Filler alone ("Sure.", "Okay.") can answer a yes-or-no question.
    return held
