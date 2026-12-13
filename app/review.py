"""FR-3: the plan is reviewed before anyone is interviewed with it.

Every operation here returns a NEW draft and revalidates the plan, so a review session cannot
walk a plan into a state the runner would refuse -- the failure would otherwise land at the
start of an interview, which is the worst moment to discover it.

The invariant the whole of Stage 3 rests on lives here too: every question in a plan is text a
person wrote or a person approved. There are exactly three ways a question gets in --

    the bank, which is curated text
    a proposal a person approved
    a person typing it here

-- and `add` treats the third as curated for the honest reason that someone did write it.
Editing is the same act: an edited question is the reviewer's words now, not the model's, and
`edited_from` keeps what it was so the change is visible rather than silent.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from . import bank as bank_mod
from . import fields
from . import planner
from . import session as sess
from .bank import Bank, Question
from .planner import Assembled, Generated, JobSpec


def editable(plan: dict) -> tuple[str, ...]:
    """Phases whose questions a reviewer may touch: the ones assembly selects into. Warmup
    and closing carry the AI disclosure and the sign-off; editing those is a different decision
    from planning an interview."""
    return tuple(bank_mod.plan_shapes(plan))


@dataclass(frozen=True)
class Draft:
    plan: dict
    bank: Bank
    spec: JobSpec | None = None
    gaps: tuple[str, ...] = ()
    # Text that was changed in review, as {new: old}. Kept so a reviewer can see what they
    # altered, and so a saved plan carries the provenance rather than looking hand-written.
    edited_from: dict[str, str] = field(default_factory=dict)
    # What detection read, {field, evidence, reason}; None for a stock plan. The plan's own
    # `field` is what was planned, which the switch can change.
    detected: dict | None = None

    def questions(self, phase_id: str) -> tuple[str, ...]:
        return tuple(self._phase(phase_id).get("questions", []))

    def _phase(self, phase_id: str) -> dict:
        for ph in self.plan["phases"]:
            if ph["id"] == phase_id:
                return ph
        raise KeyError("no phase %r in this plan" % phase_id)

    @property
    def proposals(self) -> tuple[Question, ...]:
        return self.bank.proposed

    @property
    def all_questions(self) -> tuple[str, ...]:
        return tuple(q for ph in self.plan["phases"] for q in ph.get("questions", []))


def from_assembled(a: Assembled, bank: Bank, spec: JobSpec | None = None,
                   detected: dict | None = None) -> Draft:
    return Draft(plan=json.loads(json.dumps(a.plan)), bank=bank, spec=spec, gaps=a.gaps,
                 detected=detected)


def _editable(draft: Draft, phase_id: str) -> None:
    allowed = editable(draft.plan)
    if phase_id not in allowed:
        raise ValueError("%r is structural: it carries the disclosure or the sign-off, and "
                         "changing it is a different decision from planning an interview. "
                         "Editable phases: %s" % (phase_id, ", ".join(allowed)))


def _drop_generated(plan: dict, text: str) -> None:
    """A slot changed by hand is the reviewer's words now, not the model's."""
    if "generated" in plan:
        plan["generated"] = [r for r in plan["generated"] if r["text"] != text]


def _revalidated(draft: Draft, plan: dict, **changes) -> Draft:
    """Every operation goes through here. A draft that the runner would refuse is refused at
    the moment it is created, not at the start of an interview."""
    # Checked in memory: a temp file in the install folder failed where that folder is read-only,
    # and two edits at once shared it. The JSON round trip keeps the old check's refusal of
    # anything JSON cannot hold.
    sess.check_plan(json.loads(json.dumps(plan)))
    return replace(draft, plan=plan, **changes)


def _copy(draft: Draft) -> dict:
    return json.loads(json.dumps(draft.plan))


def delete(draft: Draft, phase_id: str, index: int) -> Draft:
    _editable(draft, phase_id)
    plan = _copy(draft)
    questions = [ph for ph in plan["phases"] if ph["id"] == phase_id][0]["questions"]
    if not 0 <= index < len(questions):
        raise IndexError("phase %r has %d questions" % (phase_id, len(questions)))
    if len(questions) == 1:
        raise ValueError("%r would be left with no questions, and a scored phase with none "
                         "produces a rubric denominator of zero" % phase_id)
    _drop_generated(plan, questions.pop(index))
    return _revalidated(draft, plan)


def move(draft: Draft, phase_id: str, index: int, to: int) -> Draft:
    _editable(draft, phase_id)
    plan = _copy(draft)
    questions = [ph for ph in plan["phases"] if ph["id"] == phase_id][0]["questions"]
    if not 0 <= index < len(questions) or not 0 <= to < len(questions):
        raise IndexError("phase %r has %d questions" % (phase_id, len(questions)))
    questions.insert(to, questions.pop(index))
    return _revalidated(draft, plan)


def edit(draft: Draft, phase_id: str, index: int, text: str) -> Draft:
    """Replace a question with the reviewer's own words. The result is theirs, not the
    model's, which is why no approval is involved."""
    _editable(draft, phase_id)
    new = " ".join((text or "").split())
    if not new:
        raise ValueError("a question cannot be empty")
    if not new.endswith("?") and not new.endswith("."):
        raise ValueError("a question should end with ? or . -- got %r" % new[-12:])
    plan = _copy(draft)
    questions = [ph for ph in plan["phases"] if ph["id"] == phase_id][0]["questions"]
    if not 0 <= index < len(questions):
        raise IndexError("phase %r has %d questions" % (phase_id, len(questions)))
    if new.lower() in {q.lower() for q in draft.all_questions}:
        raise ValueError("this plan already asks that")
    old, questions[index] = questions[index], new
    _drop_generated(plan, old)
    edited = dict(draft.edited_from)
    edited[new] = edited.pop(old, old)
    return _revalidated(draft, plan, edited_from=edited)


def add(draft: Draft, phase_id: str, text: str) -> Draft:
    """Add a question the reviewer wrote. Curated by definition: a person typed it."""
    _editable(draft, phase_id)
    new = " ".join((text or "").split())
    if not new:
        raise ValueError("a question cannot be empty")
    if new.lower() in {q.lower() for q in draft.all_questions}:
        raise ValueError("this plan already asks that")
    plan = _copy(draft)
    [ph for ph in plan["phases"] if ph["id"] == phase_id][0]["questions"].append(new)
    return _revalidated(draft, plan)


def add_from_bank(draft: Draft, phase_id: str, question_id: str) -> Draft:
    """Put an existing bank question into the plan. Refused unless it is askable, which is the
    same gate `assemble` applies -- a reviewer should not be able to reach past it by hand."""
    _editable(draft, phase_id)
    found = [q for q in draft.bank.questions if q.id == question_id]
    if not found:
        raise KeyError("no bank question %r" % question_id)
    q = found[0]
    if not q.askable:
        raise ValueError("%r is a proposal. %s" % (question_id, NOT_ASKABLE))
    return add(draft, phase_id, q.text)


NOT_ASKABLE = "Approve it first: a plan may only hold text a person wrote or a person approved."


def bank_for_round(draft: Draft, phase_id: str) -> list[dict]:
    """The bank questions round `phase_id` could hold (V1.3 P4): its shape and one of its
    competencies, as assembly picks spares. One that is not askable says why, so the page lists
    it without letting it in."""
    _editable(draft, phase_id)
    want = bank_mod.plan_shapes(draft.plan)[phase_id]
    mine = {c for c, p in draft.bank.phase_affinity.items() if p == phase_id}
    asked = {q.lower() for q in draft.all_questions}
    return [{"id": q.id, "text": q.text,
             "competencies": [c for c in q.competencies if c in mine],
             "level": q.min_level, "source": q.source, "askable": q.askable,
             "in_plan": q.text.lower() in asked,
             "reason": None if q.askable else NOT_ASKABLE}
            for q in draft.bank.questions
            if q.shape == want and mine.intersection(q.competencies)]


def approve(draft: Draft, question_id: str) -> Draft:
    """Approve a proposal. It becomes selectable; putting it in THIS plan is a separate act,
    so approving never silently changes the interview in front of you."""
    return replace(draft, bank=bank_mod.approve(draft.bank, question_id))


def propose_into_bank(draft: Draft, question: Question) -> Draft:
    return replace(draft, bank=bank_mod.with_question(draft.bank, question))


# --- generated slots (V1.2_PLAN D17) ---------------------------------------------------------

def slot_row(draft: Draft, n: int) -> dict:
    rows = draft.plan.get("generated") or []
    if not 0 <= n < len(rows):
        raise IndexError("this plan has %d generated slot(s)" % len(rows))
    return rows[n]


def replaceable_row(draft: Draft, n: int) -> dict:
    """Slot `n`, unless the library froze it (V1.3 D13): every reuse asks the reviewed set."""
    row = slot_row(draft, n)
    if row.get("frozen"):
        raise ValueError("this question was saved to the library as written, so it is not "
                         "replaced: edit it or delete it instead")
    return row


def _slot(plan: dict, row: dict) -> tuple[list[str], int]:
    for ph in plan["phases"]:
        if ph["id"] == row["phase"] and row["text"] in ph.get("questions", []):
            return ph["questions"], ph["questions"].index(row["text"])
    raise ValueError("the generated question is no longer in its phase")


def use_bank(draft: Draft, n: int) -> Draft:
    """Put slot `n`'s bank question back, and the slot is no longer generated."""
    replaceable_row(draft, n)
    plan = _copy(draft)
    row = plan["generated"][n]
    questions, i = _slot(plan, row)
    if row["fallback"].lower() in {q.lower() for q in draft.all_questions}:
        raise ValueError("this plan already asks the slot's bank question")
    questions[i] = row["fallback"]
    plan["generated"].pop(n)
    return _revalidated(draft, plan)


def replace_generated(draft: Draft, n: int, g: Generated, model: str | None) -> Draft:
    """Slot `n` takes another question for its duty, or keeps its own when none passed."""
    replaceable_row(draft, n)
    if not g.kept:
        raise ValueError("no new question passed the checks (%s), so the slot keeps its "
                         "question" % planner.fell_back_because(g))
    plan = _copy(draft)
    row = plan["generated"][n]
    questions, i = _slot(plan, row)
    if g.text.lower() in {q.lower() for q in draft.all_questions}:
        raise ValueError("this plan already asks that")
    questions[i] = g.text
    plan["generated"][n] = planner.generated_row(replace(g, fallback=row["fallback"]), model)
    return _revalidated(draft, plan)


def keep_generated(draft: Draft, n: int, local_path: str | Path | None = None) -> Draft:
    """Write slot `n`'s question to the local bank, approved, with its duty, so later plans
    may pick it (D12, D17). Keeping it twice changes nothing."""
    row = slot_row(draft, n)
    if row.get("kept"):
        return draft
    b = draft.bank
    if not any(q.text.lower() == row["text"].lower() for q in b.questions):
        digest = hashlib.sha256(row["text"].lower().encode("utf-8")).hexdigest()[:8]
        b = bank_mod.with_question(b, Question(
            id="gen.%s.%s" % (row["competency"], digest), text=row["text"],
            competencies=(row["competency"],), shape="star", source="generated",
            status="approved", min_level=row.get("min_level") or "junior",
            field=b.view_of or draft.plan.get("field", fields.SOFTWARE), duty=row["duty"]))
    bank_mod.save_local(b, local_path)
    plan = _copy(draft)
    plan["generated"][n]["kept"] = True
    return _revalidated(draft, plan, bank=b)


def reviewed_plan(draft: Draft) -> dict:
    """The plan as it is saved, here or to the library: with a note when it was edited by hand."""
    plan = _copy(draft)
    if draft.edited_from:
        plan["notes"] = (plan.get("notes", "") + " Reviewed by hand: %d question(s) edited."
                         % len(draft.edited_from)).strip()
    return plan


# The word cap (V1.3 D22) is checked by `sess.check_plan`. This one catches text the word count
# misses, such as a table pasted from a PDF with no spaces: 1,000 words of English is about 6,500
# characters.
NOTES_CAP_CHARS = 12_000


_LIGATURE = re.compile("[\ufb00-\ufb06]")


def plain_letters(text: str) -> str:
    """Typeset ligatures as their letters. A PDF set in Calibri gives "\ufb01nance" for "finance",
    from a file or copied out of a PDF viewer, and a quote has to match the notes letter for
    letter."""
    return _LIGATURE.sub(lambda m: unicodedata.normalize("NFKC", m.group()), text)


def set_notes(draft: Draft, text: str) -> Draft:
    """D7: the role notes, written on the plan page for any plan. Empty text removes them."""
    if not isinstance(text, str):
        raise ValueError("the role notes must be text")
    clean = plain_letters(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(clean) > NOTES_CAP_CHARS:
        raise ValueError("the role notes are %d characters; the limit is %d"
                         % (len(clean), NOTES_CAP_CHARS))
    plan = _copy(draft)
    if clean:
        plan["role_notes"] = clean
    else:
        plan.pop("role_notes", None)
    return _revalidated(draft, plan)


def with_notes(draft: Draft, notes: str | None) -> Draft:
    """The draft carrying notes from the plan it replaces, when it is the same job read again."""
    return draft if not notes else set_notes(draft, notes)


def linked(draft: Draft, link: dict | None) -> Draft:
    """The draft with its link to a library plan set, renamed or dropped (V1.3 D12)."""
    plan = _copy(draft)
    if link is None:
        plan.pop("library", None)
    else:
        plan["library"] = {"id": link["id"], "name": link["name"]}
    return replace(draft, plan=plan)


def save(draft: Draft, plan_path: str | Path, local_path: str | Path | None = None) -> None:
    """Write the reviewed plan, and the draft's generated questions to the local bank file if
    approvals happened (V1.2_PLAN D12: the shipped bank is never written). The plan
    round-trips through its validator first, so an unusable file is never written."""
    text = json.dumps(reviewed_plan(draft), indent=2, ensure_ascii=False) + "\n"
    tmp = Path(plan_path).with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    sess.load_plan(tmp)
    tmp.replace(plan_path)
    if local_path is not None:
        bank_mod.save_local(draft.bank, local_path)


# A draft outlives the process that made it: the terminal tool runs one command per process,
# and the web surface holds none of it in memory between requests. Both read and write THIS,
# rather than each carrying its own copy of the shape -- two serialisations of one structure
# drift, and the one that drifts is whichever is exercised less.
def to_json(draft: Draft) -> dict:
    return {
        "plan": draft.plan,
        "gaps": list(draft.gaps),
        "edited_from": draft.edited_from,
        "detected": draft.detected,
        "spec": None if draft.spec is None else {
            "role": draft.spec.role, "seniority": draft.spec.seniority,
            "requirements": [[r.name, r.evidence] for r in draft.spec.requirements],
            "dropped": [[r.name, r.evidence] for r in draft.spec.dropped]},
        # Every question this draft added, whatever its status. Approving one takes it out of
        # `bank.proposed`, and it is not in config/ either, so persisting only the proposals
        # lost an approval the moment it happened. They stay here rather than in the shipped
        # bank because that file is read by every future plan, and an approval belongs to this
        # review until someone saves it.
        "draft_questions": [{"id": q.id, "text": q.text, "field": q.field,
                             "competencies": list(q.competencies), "shape": q.shape,
                             "source": q.source, "status": q.status,
                             "min_level": q.min_level, "duty": q.duty}
                            for q in draft.bank.questions if q.generated],
    }


def from_json(raw: dict, bank: Bank) -> Draft:
    from .planner import JobSpec, Requirement

    b = bank
    for item in raw.get("draft_questions", []):
        if any(q.id == item["id"] for q in b.questions):
            continue
        # A draft written before 1.2 carries neither, and meant software at junior.
        b = bank_mod.with_question(b, Question(
            id=item["id"], text=item["text"], competencies=tuple(item["competencies"]),
            shape=item["shape"], source=item["source"], status=item["status"],
            min_level=item.get("min_level", "junior"),
            field=item.get("field", fields.SOFTWARE), duty=item.get("duty", "")))
    spec = None
    if raw.get("spec"):
        s = raw["spec"]
        spec = JobSpec(role=s["role"], seniority=s["seniority"],
                       requirements=tuple(Requirement(n, e) for n, e in s["requirements"]),
                       dropped=tuple(Requirement(n, e) for n, e in s["dropped"]))
    return Draft(plan=raw["plan"], bank=b, spec=spec,
                 gaps=tuple(raw.get("gaps", [])),
                 edited_from=raw.get("edited_from", {}), detected=raw.get("detected"))


def write_draft(draft: Draft, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(to_json(draft), indent=1), encoding="utf-8", newline="\n")


def read_draft(path: str | Path, bank: Bank | Callable[[str], Bank]) -> Draft:
    """`bank` may be a function of the draft's field, which a caller cannot know before
    reading it. A draft written before 1.2 is software."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if callable(bank):
        bank = bank(raw["plan"].get("field", fields.SOFTWARE))
    return from_json(raw, bank)
