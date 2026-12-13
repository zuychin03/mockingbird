"""The candidate's own questions, answered from documents (rec 8, stage 5).

The thing under test is the refusal as much as the answer. A retrieval that always finds
something is indistinguishable from one that invents, and there is no employer behind a
practice interview to invent about.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import detour  # noqa: E402
from app.provider import Completion, ProviderError  # noqa: E402

POLICY = """# What this is

Mockingbird is a practice interview. There is no employer behind it and nobody else sees how
it went.

# What it cannot tell you [cannot answer]

Anything about a real job. Salary, team size, the office, who you would report to - there is no
company here to have an answer.

# Where the recordings are

In a folder on this machine, one directory per interview, holding the transcript and any audio.

# Deleting an interview

The history page has a delete button on every row. It removes that interview's directory,
recordings included, and it is not reversible.
"""

PLAN = {
    "label": "Mixed round",
    "notes": "We are hiring a backend engineer to work on payment reconciliation in Python.",
    "rubric": {"sets_context": {"label": "Sets the scene"}},
    "phases": [
        {"id": "warmup", "questions": ["Tell me about yourself?"], "rubric_criteria": []},
        {"id": "behavioural_core", "questions": ["A time you disagreed?", "A failure?"],
         "rubric_criteria": ["sets_context"]},
    ],
}


@pytest.fixture()
def policy(tmp_path):
    p = tmp_path / "about.md"
    p.write_text(POLICY, encoding="utf-8")
    return p


@pytest.fixture()
def passages(policy):
    return detour.corpus(PLAN, policy=policy)


@pytest.fixture()
def real_corpus():
    """The document that actually ships. It is product copy with behaviour attached -- what it
    says decides what the interview can answer -- so editing it should have to come past a
    test rather than change the answers quietly."""
    return detour.corpus(PLAN)


class Said:
    """A provider that answers with whatever it was told to, and records what it was asked."""

    def __init__(self, answer="", fail=False):
        self.answer = answer
        self.fail = fail
        self.calls = []

    async def complete(self, system, user, schema=None, max_tokens=400, **kw):
        if self.fail:
            raise ProviderError("the model server is not answering")
        self.calls.append((system, user))
        return Completion(text=json.dumps({"quote": self.answer}))


def run(coro):
    return asyncio.run(coro)


# --- the corpus ------------------------------------------------------------------------------

def test_the_corpus_is_the_plan_and_the_policy_document(passages):
    docs = {p.doc for p in passages}
    assert docs == {"the plan for this interview", "how Mockingbird works"}


def test_every_plan_on_disk_builds_a_corpus():
    """This is the test the first version did not have, and it cost a 500 on `/api/session`
    the moment a real plan was loaded: `notes` is a LIST in the shipped config and a string in
    a generated one, and the fixture here was a guess at the shape. Run it against the files
    that actually exist."""
    root = Path(__file__).resolve().parent.parent
    plans = [root / "config" / "interview_swe_general.json"]
    plans += sorted((root / "data").glob("interview_*.json"))
    plans += sorted((root / "data").glob("plan_draft.json"))
    checked = 0
    for path in plans:
        if not path.exists():
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        got = detour.corpus(raw.get("plan") or raw)
        assert got, "%s produced no passages" % path.name
        assert all(isinstance(p.text, str) and p.text for p in got)
        checked += 1
    assert checked, "no plan files were found to check"


def test_the_developers_own_notes_never_reach_a_candidate():
    """`notes` in the shipped plan is a revision log -- "v2, 2026-08-22: rubric pass after log
    7.36". Read as the job description it would answer "what does this role involve?" with an
    internal changelog, which is worse than the crash that first exposed it."""
    root = Path(__file__).resolve().parent.parent
    raw = json.loads((root / "config" / "interview_swe_general.json").read_text(encoding="utf-8"))
    blob = " ".join(p.text for p in detour.corpus(raw))
    assert "log 7.36" not in blob
    assert "rubric pass" not in blob


def test_the_plan_is_described_from_the_plan_not_from_prose(policy):
    """A checked-in paragraph about what will be asked is wrong the first time a question is
    moved, and wrong in the direction of a confident false answer."""
    moved = json.loads(json.dumps(PLAN))
    moved["phases"][1]["questions"] = ["A time you disagreed?"]
    text = " ".join(p.text for p in detour.corpus(moved, policy=policy))
    assert "behavioural core (1 question)" in text
    assert "behavioural core (2 questions)" not in text


def test_an_unscored_phase_is_named_as_unscored(passages):
    scoring = next(p for p in passages if p.title == "Scoring")
    assert "Sets the scene" in scoring.text
    assert "Nothing in warmup is scored" in scoring.text


def test_a_missing_policy_document_is_not_a_crash(tmp_path):
    got = detour.corpus(PLAN, policy=tmp_path / "nothing.md")
    assert got and all(p.doc != "how Mockingbird works" for p in got)


# --- retrieval -------------------------------------------------------------------------------

def test_it_finds_the_paragraph_that_answers_the_question(passages):
    hit = detour.find(passages, "How do I delete an interview afterwards?")
    assert hit and hit[1].title == "Deleting an interview"


def test_a_question_about_nothing_in_the_corpus_finds_nothing(passages):
    """Returning the least-bad paragraph is how a practice interview starts inventing a job.
    Below the floor it declines instead, and the runner says so."""
    for asked in ("What is the weather like in Hanoi?",
                  "Do you offer remote work and what are the hours?"):
        assert detour.find(passages, asked) is None, asked


def test_a_question_about_the_job_lands_on_the_paragraph_that_refuses_it(real_corpus):
    """Against the SHIPPED policy document, not a stub. There is no employer, so salary, team
    size, the office and who you would report to all have the same answer -- and the document
    has a paragraph that absorbs them. That paragraph being RETRIEVED is what keeps these off
    whatever else happens to share a word with them: without it, "who would I report to?" lands
    on the paragraph about reports.

    An earlier version of this test used a stub corpus with no such paragraph, so it asserted a
    decline and passed without ever exercising the case that matters."""
    for asked in ("What does the role pay?",
                  "How many people would be on my team?",
                  "Where is the office?",
                  "Who would I report to?",
                  "What is the tech stack for the role?"):
        hit = detour.find(real_corpus, asked)
        assert hit is not None, asked
        assert hit[1].title == "What it cannot tell you", "%s -> %s" % (asked, hit[1].title)
        assert hit[1].decline, "%s reached a paragraph that would be composed from" % asked


@pytest.mark.parametrize("asked", [
    "Who's going to be my manager?",
    "Is there a bonus on top of the base pay?",
    "Do you offer flexible hours?",
    "Is there staff parking at the hospital?",
    "How many days of annual leave would I get?",
])
def test_the_refusal_names_what_job_questions_ask_about(real_corpus, asked):
    """Since D23 this section is the only thing between a job question and the whole document,
    and read whole the local model answered these with "There is no employer behind it..." (08/12).
    Widened that day, so they decline on it without a call."""
    hit = detour.find(real_corpus, asked)
    assert hit and hit[1].decline, (asked, hit and hit[1].title)


@pytest.mark.parametrize("asked", [
    "Am I talking to a real person right now?",
    "Can I clear out my old practice runs?",
    "Can I send my results to a friend?",
    "How many questions are you going to ask me?",
])
def test_questions_about_the_interview_do_not_land_on_the_refusal(real_corpus, asked):
    hit = detour.find(real_corpus, asked)
    assert not (hit and hit[1].decline), asked


def test_a_phrase_decides_a_tie_that_corpus_order_would_get_wrong(real_corpus):
    """"Who would I report to?" has one content word, so every paragraph containing "report"
    scores 1.0 and the winner was whichever came first -- which was the paragraph about
    REPORTS. "report to" appears as a phrase in only one of them."""
    hit = detour.find(real_corpus, "Who would I report to?")
    assert hit and hit[0] == pytest.approx(1.0)
    assert hit[1].title == "What it cannot tell you"


@pytest.mark.parametrize("asked,want", [
    # "happens" put this on the paragraph about what Mockingbird is, where it was answered with
    # "Your recording is deleted immediately" -- false
    ("What happens to my recording after this?", "Where the recordings and transcripts are"),
    # "anything" put this on the refusal paragraph, so a question the documents answer declined
    ("Is anything sent to the cloud?", "Where the recordings and transcripts are"),
    # "else" is NOT a stop word: it is what joins these two
    ("Does anyone else see how I did?", "What this is"),
    # "any" answered this with where the recordings are stored
    ("Do you have any tips for me?", None),
    # "feedback" was in no paragraph, so "how it went" put this on What this is, where it was
    # answered with "nobody else sees how it went"
    ("And how will I get feedback on how this interview went?", "How answers are scored"),
    # "know" put this on the refusal paragraph ("what it knows about the role")
    ("How will I know how I did?", "How answers are scored"),
    # no paragraph said "results"
    ("When do I see my results?", "How answers are scored"),
])
def test_a_generic_word_does_not_steer_retrieval(real_corpus, asked, want):
    hit = detour.find(real_corpus, asked)
    assert (hit[1].title if hit else None) == want, (asked, hit and hit[1].title)


@pytest.mark.parametrize("asked,quote", [
    ("What happens to my recording after this?",
     "A recording stays on the machine running this after the interview ends, in the "
     "interview's own folder."),
    ("And how will I get feedback on how this interview went?",
     "Feedback on how the interview went comes in the report, not during the interview."),
    ("How will I know how I did?",
     "You get your results, and know how you did, when you open the report after the "
     "interview."),
    ("When do I see my results?",
     "You get your results, and know how you did, when you open the report after the "
     "interview."),
])
def test_the_document_has_a_sentence_that_answers_each_closing_question(real_corpus, asked,
                                                                         quote):
    """Without one, Groq and Gemini quoted nothing and the candidate heard "I can't answer", and
    the local model quoted the nearest sentence, once wrongly (16/11). Each is spoken alone, so it
    must not lean on the sentence before it."""
    said, _ = run(detour.answer(Said(quote), asked, real_corpus))
    assert said == quote


def test_different_forms_of_a_word_still_match(real_corpus):
    """The document says "exported"; nobody asks that way. Without folding, the only paragraph
    about exporting matched nothing the question said and lost a tie to SCORING."""
    hit = detour.find(real_corpus, "Can I export the report?")
    assert hit and hit[1].title == "Taking a report with you"


def test_a_question_about_the_job_does_not_match_the_plan_on_its_title():
    """The plan's label is the job title. In the Sections paragraph it answered "What support do
    graduate nurses get in their first few months on this ward?" with how many questions the
    interview has (16/11)."""
    plan = dict(PLAN, label="Registered Nurse, Surgical Ward (junior)")
    got = detour.corpus(plan)
    assert not any("Surgical Ward" in p.text for p in got)
    hit = detour.find(got, "What support do graduate nurses get in their first few months on "
                           "this ward?")
    assert hit is None or hit[1].decline, hit and hit[1].title


def test_a_common_word_decides_nothing(passages):
    """"interview" is in nearly every paragraph. If it carried weight, every question that
    contained it would match the longest paragraph rather than the right one."""
    hit = detour.find(passages, "What does this interview cover?")
    assert hit and hit[1].title == "Sections and length"


# --- only the document's own words are ever spoken --------------------------------------------
# The old check measured what share of a COMPOSED answer's words appeared in the passage. It let
# through "Your recording is deleted immediately after the interview" -- false -- because
# generic words carried it. These are the fabrications that reached, or could reach, a candidate.

FABRICATIONS = [
    # the one that was spoken, 21/09/2026, retrieved against the wrong paragraph
    ("What happens to my recording after this?",
     "Your recording is deleted immediately after the interview. Nothing else happens to it."),
    # rebuilt from the deletion paragraph's own words, false, and it scores well on any overlap
    ("What happens to my recording after this?",
     "Your recordings are removed from the history page when the interview ends."),
    # a true sentence with a false clause appended
    ("How do I delete an interview?",
     "The history page has a delete button on every row, and recordings are deleted after a "
     "week anyway."),
    # facts from nowhere
    ("How big is the team?", "The team is eight engineers in Manchester on 75000 pounds."),
]


@pytest.mark.parametrize("asked,said", FABRICATIONS)
def test_a_fabrication_is_never_spoken(real_corpus, asked, said):
    got = run(detour.answer(Said(said), asked, real_corpus))
    assert got is None or said not in got[0], got


def test_what_is_spoken_is_the_documents_text_not_the_models(passages):
    """The quote only LOCATES the answer. A model that tidies while copying -- a possessive
    dropped, a comma lost -- never puts its tidying into the room."""
    p = Said("It removes that interview directory, recordings included and it is not "
             "reversible.")
    said, _ = run(detour.answer(p, "How do I delete an interview?", passages))
    assert "that interview's directory, recordings included, and" in said


def test_a_paraphrase_is_not_a_quote(passages):
    """Reordering is composing. "including the recordings" for "recordings included" is a
    small change, and it is exactly the kind a model makes when it is writing its own sentence
    rather than copying -- so it declines, the same line `observe._grounded` draws for scores."""
    p = Said("It removes that interview's directory, including the recordings, and it is not "
             "reversible.")
    assert run(detour.answer(p, "How do I delete an interview?", passages)) is None


def test_a_fragment_is_spoken_as_its_whole_sentence(real_corpus):
    """Measured live: the model quoted a clause from the middle of a sentence -- "says how much
    space it is using, and states whether..." -- which is true and cannot be said aloud."""
    p = Said("says how much space it is using, and states whether anything is sent off the "
             "machine")
    said, _ = run(detour.answer(p, "What happens to my recording after this?", real_corpus))
    assert said.startswith("The history page names the exact path")
    assert said.endswith(".")


def test_a_sentence_that_leans_back_brings_the_one_it_leans_on(passages):
    """Spoken alone, "It removes that interview's directory" answered "how do I delete an
    interview?" without ever saying what "it" was."""
    p = Said("It removes that interview's directory, recordings included, and it is not "
             "reversible.")
    said, _ = run(detour.answer(p, "How do I delete an interview?", passages))
    assert said.startswith("The history page has a delete button on every row.")


def test_a_quote_that_cannot_be_located_is_never_spoken_as_itself():
    """Unreachable while `quoted` holds, and kept for the day it does not: with nothing to
    locate, speaking the quote would put the model's own words into the room after all."""
    assert detour._sentences_around("totally unrelated words about something else",
                                    "The history page has a delete button on every row.") == ""


def test_a_quote_that_is_not_in_the_note_declines_rather_than_falling_back(passages):
    """There used to be a fallback that read out the passage's first sentences, which answered
    "do you have any tips?" with where the recordings are stored. A decline is honest; an
    unrelated true sentence only sounds like an answer."""
    p = Said("You should practise your answers out loud every day.")
    assert run(detour.answer(p, "How do I delete an interview?", passages)) is None


# --- answering -------------------------------------------------------------------------------

def test_a_quoted_answer_is_spoken_with_its_source(passages):
    p = Said("The history page has a delete button on every row.")
    got = run(detour.answer(p, "How do I delete an interview?", passages))
    assert got is not None
    said, cite = got
    assert "delete button" in said
    assert cite.startswith("how Mockingbird works")


def test_the_plan_and_the_policy_document_are_given_whole_and_nothing_else(passages):
    """D23. The refusal section is never shown, and the plan's own `notes` -- a revision log --
    never reach the corpus at all."""
    p = Said("")
    run(detour.answer(p, "How do I delete an interview?", passages))
    system, user = p.calls[0]
    assert system == detour.ABOUT_SYSTEM
    assert "## Deleting an interview" in user and "## Sections and length" in user
    assert "delete button" in user and "one directory per interview" in user
    assert "Anything about a real job" not in user and "What it cannot tell you" not in user
    assert "payment reconciliation" not in user


def test_an_empty_answer_declines(passages):
    p = Said("")
    assert run(detour.answer(p, "How do I delete an interview?", passages)) is None


def test_a_question_no_keyword_reaches_is_still_read_against_the_whole_document(real_corpus):
    """"Are you an AI?" has no word the keyword scorer keeps, so one retrieved passage never
    reached it and it declined (D23)."""
    assert detour.find(real_corpus, "Are you an AI?") is None
    p = Said("A language model, following a plan that a person wrote and approved before the "
             "interview started.")
    said, cite = run(detour.answer(p, "Are you an AI?", real_corpus))
    assert said.startswith("A language model") and cite.endswith("Who is asking the questions")


def test_an_off_topic_question_reaches_the_model_and_its_invention_is_not_spoken(passages):
    """Since D23 a question no passage matches is read against the whole document, so it costs
    a call; what keeps it honest is the quote check, not the retrieval."""
    p = Said("I would happily make something up.")
    assert run(detour.answer(p, "What is the weather like in Hanoi?", passages)) is None
    assert len(p.calls) == 1


def test_a_quote_across_two_paragraphs_of_one_section_is_spoken_whole(real_corpus):
    both = ("There is no single grade and no mark out of ten, because a number tells you how you "
            "did and not what to change. Scoring runs when you open the report, which is why it "
            "takes a minute.")
    said, cite = run(detour.answer(Said(both), "Do I get a mark out of ten?", real_corpus))
    assert said == both and cite == "how Mockingbird works, How answers are scored"


def test_a_refusal_paragraph_declines_without_a_model_call(real_corpus):
    """Measured against qwen: composing from it read the document's own third-person prose
    aloud -- "Anything about a real job. Salary, team size, the office ... there is no company
    here to have an answer" -- in reply to someone who asked what the job pays. The runner's
    `QUESTION_NOTED` was written for this moment and is better than anything assembled from a
    page about the product. Against the shipped document: since D23 this check is the only
    thing that keeps a job question from the model."""
    p = Said("The team is eight engineers in Manchester.")
    for asked in ("What does the role pay?", "Who would I report to?"):
        assert run(detour.answer(p, asked, real_corpus)) is None, asked
    assert p.calls == [], "a refusal paragraph was composed from"


def test_the_answer_is_cited_to_the_passage_the_quote_is_found_in(real_corpus):
    """`quoted` passes this sentence against the paragraph about recordings too, on scattered
    letters, and that paragraph comes first in the document."""
    p = Said("The history page has a delete button on every row.")
    said, cite = run(detour.answer(p, "Can I clear out my old practice runs?", real_corpus))
    assert cite == "how Mockingbird works, Deleting an interview"
    assert said.startswith("The history page has a delete button")


def test_the_marker_is_stripped_from_the_title_it_marks(passages):
    """It is machine-readable, not something to read out or retrieve on."""
    refusal = next(x for x in passages if x.decline)
    assert refusal.title == "What it cannot tell you"
    assert "cannot answer]" not in refusal.cite


# --- role notes (V1.3 P3, D14) -----------------------------------------------------------------

NOTES = """# Who you would work with

You would report to Priya, the engineering lead, and pair most often with the two backend
engineers who own the booking engine.

# On call

Nobody is put on call in their first eight weeks. On-call runs one week at a time.

# Pay and the offer [cannot answer]

The recruiter handles salary and any offer after the interviews.
"""


def _with_notes(notes=NOTES):
    return detour.corpus(dict(PLAN, role_notes=notes))


def _mine(passages):
    return [p for p in passages if p.doc == detour.NOTES_DOC]


def _para(*sizes):
    """One paragraph of sentences with these word counts."""
    return " ".join("S%d %s." % (i, " ".join(["word"] * (n - 1))) for i, n in enumerate(sizes))


def test_role_notes_are_a_document_of_their_own():
    got = _with_notes()
    assert [p.title for p in _mine(got)] == ["Who you would work with", "On call",
                                             "Pay and the offer"]
    assert [p.decline for p in _mine(got)] == [False, False, True]
    assert [p for p in got if p.doc != detour.NOTES_DOC] == detour.corpus(PLAN)


@pytest.mark.parametrize("notes", [None, "", "   \n\n", ["not", "text"], {"a": 1}])
def test_no_notes_or_notes_of_another_shape_add_nothing(notes):
    assert detour.corpus(dict(PLAN, role_notes=notes)) == detour.corpus(PLAN)


def test_headingless_notes_are_split_into_paragraphs():
    mine = _mine(_with_notes("Rosters come out four weeks ahead.\n\nHandover is at the "
                             "bedside.\nIt takes thirty minutes."))
    assert [p.text for p in mine] == ["Rosters come out four weeks ahead.",
                                      "Handover is at the bedside. It takes thirty minutes."]
    assert [p.cite for p in mine] == ["your notes", "your notes"]


def test_list_markers_are_dropped_and_each_item_ends_as_a_sentence():
    mine = _mine(_with_notes("# Working here\n\n- Hybrid: three days in the office.\n"
                             "- Two days at home\n\n# Stack\n\n* Python\n\u2022 Go\n"
                             "1. Kubernetes\n2) Postgres,\n-5 degrees in the cool room."))
    assert [p.text for p in mine] == [
        "Hybrid: three days in the office. Two days at home.",
        "Python. Go. Kubernetes. Postgres, -5 degrees in the cool room."]


class Calls:
    """A provider that gives each call its own answer, in order, and records the prompts."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    async def complete(self, system, user, schema=None, max_tokens=400, **kw):
        self.calls.append((system, user))
        return Completion(text=json.dumps({"quote": self.answers.pop(0) if self.answers else ""}))


def test_the_notes_are_read_whole_and_first():
    """D22: one keyword-picked passage reached the answer for 18 of 38 questions on 03/12, and
    the model quoted it right every time it did. Given the whole notes, it can always see it."""
    p = Calls("You would report to Priya, the engineering lead")
    said, cite = run(detour.answer(p, "Who would I report to?", _with_notes()))
    assert said.startswith("You would report to Priya") and said.endswith("booking engine.")
    assert cite == "your notes, Who you would work with"
    assert len(p.calls) == 1
    system, user = p.calls[0]
    assert system == detour.NOTES_SYSTEM
    assert "## Who you would work with" in user and "## On call" in user
    assert "Nobody is put on call" in user


def test_a_list_is_spoken_without_its_markers():
    notes = "# Working here\n\n- Hybrid: three days in the office.\n- Two days at home"
    p = Calls("Hybrid: three days in the office. Two days at home.")
    said, cite = run(detour.answer(p, "Is the role hybrid?", _with_notes(notes)))
    assert said == "Hybrid: three days in the office. Two days at home."
    assert cite == "your notes, Working here" and "- " not in p.calls[0][1]


BENEFITS = ("# Benefits\n\n- A learning budget of $2,000 a year and two study days\n"
            "- Salary packaging and an employee share plan\n- On call is paid an allowance")


def test_a_pay_question_is_not_answered_by_a_sentence_without_an_amount():
    """Seen live on 13/12: "What is the salary?" got "Salary packaging and an employee share
    plan." It is the notes' own sentence, so only the missing amount can catch it."""
    p = Calls("Salary packaging and an employee share plan.", "")
    assert run(detour.answer(p, "What is the salary?", _with_notes(BENEFITS))) is None


def test_an_amount_asked_for_and_given_is_answered():
    p = Calls("A learning budget of $2,000 a year and two study days.")
    said, cite = run(detour.answer(p, "How much is the learning budget?", _with_notes(BENEFITS)))
    assert said == "A learning budget of $2,000 a year and two study days."
    assert cite == "your notes, Benefits"


def test_a_question_about_pay_that_is_not_an_amount_is_left_to_the_reader():
    p = Calls("On call is paid an allowance.")
    said, _ = run(detour.answer(p, "Is on call paid?", _with_notes(BENEFITS)))
    assert said == "On call is paid an allowance."


@pytest.mark.parametrize("question, asks", [
    ("What is the salary?", True),
    ("What's the salary range for this role?", True),
    ("What's the pay rate for a graduate nurse?", True),
    ("What does the role pay?", True),
    ("How much is the learning budget each year?", True),
    ("Is there a cap on how much the company will put towards a course?", True),
    ("What's the pay like?", False),            # a description, not an amount
    ("Is on call paid?", False),
    ("Are we paid weekly or fortnightly?", False),
    ("How much leave do I get?", False),        # an amount, but not of money
    ("How much travel is there?", False),
    ("How many patients would I usually look after?", False),
    ("Who would I report to?", False),
])
def test_which_questions_ask_how_much_money(question, asks):
    assert detour.asks_amount(question) is asks


def test_a_cannot_answer_section_is_never_shown_to_the_reader():
    """The first prototype showed them, and the model read "The recruiter handles salary..." to
    a candidate who had asked when they would find out how they did."""
    p = Calls("The recruiter handles salary and any offer after the interviews.")
    assert run(detour.answer(p, "What is the salary for this role?", _with_notes())) is None
    assert len(p.calls) == 1, "the refusal it fell back to was composed from"
    assert "recruiter" not in p.calls[0][1] and "Pay and the offer" not in p.calls[0][1]


def test_when_the_notes_give_nothing_the_policy_document_answers():
    p = Calls("", "The history page has a delete button on every row.")
    said, cite = run(detour.answer(p, "How do I delete an interview?", _with_notes()))
    assert "delete button" in said and cite == "how Mockingbird works, Deleting an interview"
    assert [s for s, _ in p.calls] == [detour.NOTES_SYSTEM, detour.ABOUT_SYSTEM]
    assert "Priya" not in p.calls[1][1]


def test_a_quote_that_is_not_the_notes_own_words_falls_back_to_the_refusal():
    """A fabrication from the notes is checked like any quote; the question then reaches the
    policy document's refusal, which declines without a call."""
    p = Calls("You would report to the chief executive, who sits in Melbourne.")
    assert run(detour.answer(p, "Who would I report to?", _with_notes())) is None
    assert len(p.calls) == 1


def test_a_quote_across_a_paragraph_break_is_spoken_whole():
    notes = ("# The team\n\nYou would work with four engineers.\n\n"
             "The designer is shared with another team.")
    both = "You would work with four engineers. The designer is shared with another team."
    said, cite = run(detour.answer(Calls(both), "Who would I work with?", _with_notes(notes)))
    assert said == both and cite == "your notes, The team"


def test_without_notes_only_the_plan_and_the_policy_document_are_read(passages):
    p = Said("The history page has a delete button on every row.")
    run(detour.answer(p, "How do I delete an interview?", passages))
    assert [s for s, _ in p.calls] == [detour.ABOUT_SYSTEM]


@pytest.mark.parametrize("notes,ok", [("word " * 1000, True), ("word " * 1001, False),
                                      (["a", "list"], False), (None, True)])
def test_role_notes_are_capped_where_a_plan_is_checked(notes, ok):
    """D22: read whole, the notes went wrong more often past 1,000 words."""
    from app import session
    plan = {"phases": []} if notes is None else {"phases": [], "role_notes": notes}
    if ok:
        assert session.check_plan(plan) is plan
    else:
        with pytest.raises(ValueError):
            session.check_plan(plan)


def test_a_long_notes_paragraph_is_cut_into_windows_at_sentence_ends():
    body = _para(*[20] * 13)
    got = detour._windows(body)
    assert [len(w.split()) for w in got] == [80, 100, 80]
    assert all(w.endswith(".") for w in got)
    assert " ".join(got) == body


def test_a_paragraph_at_the_limit_or_a_single_long_sentence_stays_whole():
    for body in (_para(60, 60), _para(150)):
        assert detour._windows(body) == [body]


def test_sentences_longer_than_a_window_are_never_cut_inside():
    assert [len(w.split()) for w in detour._windows(_para(130, 130))] == [130, 130]
    assert [len(w.split()) for w in detour._windows(_para(10, 130, 10))] == [10, 130, 10]


def test_each_window_keeps_its_heading():
    mine = _mine(_with_notes("# The first month\n\n" + _para(*[20] * 13)))
    assert len(mine) == 3 and {p.title for p in mine} == {"The first month"}


def test_the_policy_document_is_never_cut(tmp_path):
    long = tmp_path / "about.md"
    long.write_text("# Long\n\n" + _para(*[20] * 13), encoding="utf-8")
    assert len([p for p in detour.corpus(PLAN, policy=long)
                if p.doc == detour.POLICY_DOC]) == 1
