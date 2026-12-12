"""The plan library (V1.3 D6, D11): plans kept to reuse, one file each in data/plans/.

The draft and the current plan stay the only plans the page edits and an interview starts from
(D12); the library is where plans wait between uses. No index file: the folder is the list, and
it holds a few dozen plans at most. The installer never touches data\\, so upgrades keep it.

Saving freezes the questions a model wrote (D13), so every reuse asks the same reviewed set. An
exported file is the library file itself, and importing one makes a new library plan (D10, D18).
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import fields
from . import session as sess

ROOT = Path(__file__).resolve().parent.parent
PLANS = ROOT / "data" / "plans"
FORMAT = "mockingbird-plan"
VERSION = 1
NAME_MAX = 80
IMPORT_MAX_BYTES = 2 * 1024 * 1024
SUFFIX = ".mockingbird-plan.json"

_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# Windows refuses these in a file name; the rest of a plan's name is kept.
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def _name(name) -> str:
    n = " ".join(str(name or "").split())
    if not n:
        raise ValueError("a library plan needs a name")
    if len(n) > NAME_MAX:
        raise ValueError("a name is at most %d characters" % NAME_MAX)
    return n


def _path(plan_id) -> Path:
    if not isinstance(plan_id, str) or not _ID.match(plan_id):
        raise KeyError("no plan %r in the library" % plan_id)
    p = PLANS / (plan_id + ".json")
    if not p.is_file():
        raise KeyError("no plan %r in the library" % plan_id)
    return p


def _write(record: dict) -> None:
    sess.write_atomic(PLANS / (record["library"]["id"] + ".json"),
                      json.dumps(record, indent=1, ensure_ascii=False) + "\n")


def _new_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40].strip("-") or "plan"
    base = "%s-%s" % (slug, datetime.now().strftime("%Y%m%d-%H%M%S"))
    plan_id, n = base, 2
    while (PLANS / (plan_id + ".json")).exists():
        plan_id, n = "%s-%d" % (base, n), n + 1
    return plan_id


def _taken(skip: str | None = None) -> set[str]:
    return {e["name"].lower() for e in entries() if e["id"] != skip}


def _free(name: str, suffix: str) -> str:
    """`name`, else "name (suffix)", "name (suffix 2)" and so on: the first the library lacks."""
    taken = _taken()
    if name.lower() not in taken:
        return name
    n = 1
    while True:
        tail = " (%s)" % (suffix if n == 1 else "%s %d" % (suffix, n))
        candidate = name[:NAME_MAX - len(tail)].rstrip() + tail
        if candidate.lower() not in taken:
            return candidate
        n += 1


def _shape(plan) -> None:
    """What `session.check_plan` assumes rather than checks: an imported file can hold anything."""
    if not isinstance(plan, dict):
        raise ValueError("the file holds no plan")
    phases = plan.get("phases")
    if not isinstance(phases, list) or not phases or not all(isinstance(p, dict) for p in phases):
        raise ValueError("the plan has no rounds")
    for ph in phases:
        qs = ph.get("questions", [])
        if (not isinstance(ph.get("id"), str) or not isinstance(qs, list)
                or not all(isinstance(q, str) for q in qs)):
            raise ValueError("round %r is not a list of questions" % ph.get("id"))
    field = plan.get("field", fields.SOFTWARE)
    if field not in fields.FIELDS:
        raise ValueError("the plan is for %r, a field this version of Mockingbird does not know"
                         % field)
    jd = plan.get("job_description")
    if jd is not None and not (isinstance(jd, dict) and isinstance(jd.get("text"), str)):
        raise ValueError("the plan's job description is not text")
    rows = plan.get("generated")
    if rows is not None and not (isinstance(rows, list)
                                 and all(isinstance(r, dict) for r in rows)):
        raise ValueError("the plan's written questions are not a list")
    notes = plan.get("notes")
    if notes is not None and not isinstance(notes, str) and not (
            isinstance(notes, list) and all(isinstance(n, str) for n in notes)):
        raise ValueError("the plan's notes are not text")


def _stored(plan) -> dict:
    """The plan as the library keeps it: checked, without the draft's link to a library plan,
    and with its written questions frozen (D13)."""
    _shape(plan)
    p = json.loads(json.dumps(plan))
    p.pop("library", None)
    # A shipped template's notes are a list of lines; a draft's, which the plan page reads, are
    # one string.
    if isinstance(p.get("notes"), list):
        p["notes"] = " ".join(p["notes"])
    sess.check_plan(p)
    for row in p.get("generated") or []:
        row["frozen"] = True
    return p


def _entry(plan_id: str, record: dict) -> dict:
    lib, plan = record["library"], record["plan"]
    field = plan.get("field", fields.SOFTWARE)
    known = fields.FIELDS.get(field)
    return {
        "id": plan_id,
        "name": lib["name"],
        "field": field,
        "field_label": known.label if known else field,
        "label": plan.get("label"),
        "questions": sum(len(ph.get("questions", [])) for ph in plan["phases"]),
        "description": bool((plan.get("job_description") or {}).get("text")),
        "notes": bool((plan.get("role_notes") or "").strip()),
        "saved_at": lib.get("saved_at"),
        "updated_at": lib.get("updated_at"),
        "last_used": lib.get("last_used"),
    }


def entries() -> list[dict]:
    """Every library plan, the most recently used or saved first. A file that cannot be read is
    left out, so one broken plan does not hide the rest."""
    out = []
    if not PLANS.is_dir():
        return out
    for path in PLANS.glob("*.json"):
        if not _ID.match(path.stem):
            continue
        try:
            out.append(_entry(path.stem, json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    out.sort(key=lambda e: (max(e["last_used"] or "", e["updated_at"] or ""), e["name"]),
             reverse=True)
    return out


def get(plan_id: str) -> dict:
    """The whole library file. Its name in the folder is its id, whatever the file says."""
    record = json.loads(_path(plan_id).read_text(encoding="utf-8"))
    record["library"]["id"] = plan_id
    return record


def save(plan: dict, name: str, plan_id: str | None = None) -> dict:
    """Keep `plan` as a new library plan, or over `plan_id` (D12's "Update <name>")."""
    name = _name(name)
    stored = _stored(plan)
    at = sess.now()
    if plan_id is None:
        lib = {"id": _new_id(name), "name": name, "saved_at": at, "updated_at": at,
               "last_used": None}
    else:
        lib = dict(get(plan_id)["library"], name=name, updated_at=at)
    if name.lower() in _taken(skip=lib["id"] if plan_id else None):
        raise ValueError("the library already has a plan called %r: update that one, or choose "
                         "another name" % name)
    record = {"format": FORMAT, "version": VERSION, "library": lib, "plan": stored}
    _write(record)
    return record


def holds(plan_id: str, plan: dict) -> bool:
    """Whether library plan `plan_id` already keeps `plan` as saving it would."""
    try:
        return get(plan_id)["plan"] == _stored(plan)
    except (KeyError, ValueError, OSError):
        return False


def rename(plan_id: str, name: str) -> dict:
    record = get(plan_id)
    name = _name(name)
    if name.lower() in _taken(skip=plan_id):
        raise ValueError("the library already has a plan called %r" % name)
    record["library"]["name"] = name
    _write(record)
    return record


def duplicate(plan_id: str) -> dict:
    record = get(plan_id)
    name = _free(record["library"]["name"], "copy")
    at = sess.now()
    record["library"] = {"id": _new_id(name), "name": name, "saved_at": at, "updated_at": at,
                         "last_used": None}
    _write(record)
    return record


def delete(plan_id: str) -> None:
    _path(plan_id).unlink()


def mark_used(plan_id: str) -> dict:
    """An interview is starting from this plan."""
    record = get(plan_id)
    record["library"]["last_used"] = sess.now()
    _write(record)
    return record


def filename(name: str) -> str:
    stem = " ".join(_UNSAFE.sub("-", name).split()).strip(" .") or "plan"
    return stem + SUFFIX


def export(plan_id: str, description: bool = True, notes: bool = True) -> tuple[str, str]:
    """The file name and text of an export. The questions always go; the description and the
    notes only when ticked (D10). Without the description, the lines quoted from it beside
    written questions go too."""
    record = get(plan_id)
    lib = {k: v for k, v in record["library"].items() if k != "last_used"}
    plan = record["plan"]
    if not description:
        plan.pop("job_description", None)
        for row in plan.get("generated") or []:
            row["duty"] = ""
    if not notes:
        plan.pop("role_notes", None)
    out = {"format": FORMAT, "version": VERSION, "library": lib, "plan": plan}
    return filename(lib["name"]), json.dumps(out, indent=1, ensure_ascii=False) + "\n"


def import_plan(data: bytes) -> dict:
    """A new library plan from an exported file, with a new id (D18). Its questions are fixed
    text, so one this computer's bank lacks is still asked as written."""
    if len(data) > IMPORT_MAX_BYTES:
        raise ValueError("the file is %.1f MB; a plan file is at most 2 MB"
                         % (len(data) / 1024 / 1024))
    try:
        raw = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("this is not a Mockingbird plan file: it is not JSON text") from None
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise ValueError("this is not a Mockingbird plan file")
    version = raw.get("version")
    if not isinstance(version, int) or version < 1:
        raise ValueError("this plan file has no version")
    if version > VERSION:
        raise ValueError("this plan file was made by a newer Mockingbird; update this one to "
                         "import it")
    plan = _stored(raw.get("plan"))
    lib = raw.get("library") if isinstance(raw.get("library"), dict) else {}
    given = " ".join(str(lib.get("name") or plan.get("label") or "").split())[:NAME_MAX]
    name = _free(given or "Imported plan", "imported")
    at = sess.now()
    record = {"format": FORMAT, "version": VERSION,
              "library": {"id": _new_id(name), "name": name, "saved_at": at, "updated_at": at,
                          "last_used": None},
              "plan": plan}
    _write(record)
    return record
