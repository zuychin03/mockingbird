"""The plan library (V1.3 P4 step 1): saved plans, one file each, exported and imported whole."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import library, session as sess  # noqa: E402

CONFIG = Path(__file__).resolve().parent.parent / "config"


def _plan(notes: str | None = "Hours: 9 to 5.") -> dict:
    plan = json.loads((CONFIG / "interview_swe_general.json").read_text(encoding="utf-8"))
    written = "Tell me about a time you kept a payments API fast under load."
    core = next(ph for ph in plan["phases"] if ph["id"] == "behavioural_core")
    core["questions"][0] = written
    plan["field"] = "software"
    plan["job_description"] = {"text": "Backend engineer. You will keep our payments API fast.",
                               "role": "Backend Engineer", "seniority": "mid"}
    plan["generated"] = [{"phase": "behavioural_core", "text": written,
                          "duty": "You will keep our payments API fast.",
                          "competency": "ownership", "fallback": "A bank question?",
                          "model": "qwen", "kept": False}]
    if notes is not None:
        plan["role_notes"] = notes
    return plan


@pytest.fixture()
def clock(monkeypatch):
    """`sess.now` has one-second steps; a test that orders by time sets them."""
    times = iter("2026-12-10T0%d:00:00+00:00" % n for n in range(10))
    monkeypatch.setattr(sess, "now", lambda: next(times))


def test_a_computer_with_no_plans_folder_has_an_empty_library():
    assert not library.PLANS.exists()
    assert library.entries() == []


def test_a_saved_plan_is_one_file_named_by_its_id():
    record = library.save(_plan(), "Backend Engineer 10/12/2026")
    lib = record["library"]
    assert lib["id"].startswith("backend-engineer-10-12-2026-")
    path = library.PLANS / (lib["id"] + ".json")
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["format"] == "mockingbird-plan" and on_disk["version"] == 1
    assert on_disk["library"]["name"] == "Backend Engineer 10/12/2026"
    assert on_disk["library"]["last_used"] is None
    [entry] = library.entries()
    assert entry["id"] == lib["id"]
    assert entry["field"] == "software"
    assert entry["questions"] == sum(len(ph["questions"]) for ph in _plan()["phases"])
    assert entry["description"] is True and entry["notes"] is True


def test_saving_freezes_written_questions_and_drops_the_drafts_link():
    """D13: every reuse asks the same reviewed set, so the page offers no Replace for them."""
    plan = _plan()
    plan["library"] = {"id": "old-20261201-000000", "name": "Old"}
    record = library.save(plan, "Backend")
    assert "library" not in record["plan"]
    assert [r["frozen"] for r in record["plan"]["generated"]] == [True]
    assert "frozen" not in plan["generated"][0]


def test_a_plan_the_runner_would_refuse_is_not_saved():
    plan = _plan()
    plan["phases"][0]["type"] = "freeform"
    with pytest.raises(ValueError, match="no handler implements"):
        library.save(plan, "Broken")
    assert library.entries() == []


def test_notes_over_the_cap_are_not_saved():
    with pytest.raises(ValueError, match="limit is 1000"):
        library.save(_plan("word " * 1001), "Long notes")


def test_names_are_unique_in_the_library():
    library.save(_plan(), "Backend")
    with pytest.raises(ValueError, match="already has a plan called"):
        library.save(_plan(), "  backend ")
    with pytest.raises(ValueError, match="needs a name"):
        library.save(_plan(), "   ")
    with pytest.raises(ValueError, match="at most 80"):
        library.save(_plan(), "x" * 81)


def test_update_keeps_the_id_and_the_first_saved_date(clock):
    first = library.save(_plan(), "Backend")["library"]
    plan = _plan(notes="Hours: 8 to 4.")
    again = library.save(plan, "Backend, revised", plan_id=first["id"])
    assert again["library"]["id"] == first["id"]
    assert again["library"]["saved_at"] == first["saved_at"]
    assert again["library"]["updated_at"] > first["updated_at"]
    assert library.get(first["id"])["plan"]["role_notes"] == "Hours: 8 to 4."
    assert [e["name"] for e in library.entries()] == ["Backend, revised"]


def test_update_may_keep_its_own_name_but_not_take_another():
    a = library.save(_plan(), "Backend")["library"]["id"]
    library.save(_plan(), "Frontend")
    library.save(_plan(), "Backend", plan_id=a)
    with pytest.raises(ValueError, match="already has a plan called"):
        library.save(_plan(), "Frontend", plan_id=a)


def test_rename():
    a = library.save(_plan(), "Backend")["library"]["id"]
    library.save(_plan(), "Frontend")
    assert library.rename(a, "  Backend   2027 ")["library"]["name"] == "Backend 2027"
    with pytest.raises(ValueError, match="already has a plan called"):
        library.rename(a, "frontend")
    with pytest.raises(ValueError, match="needs a name"):
        library.rename(a, "")


@pytest.mark.parametrize("bad", ["nope-20261210-000000", "../plans", "..\\x", "", None,
                                 "UPPER-1"])
def test_an_unknown_or_unsafe_id_is_not_found(bad):
    with pytest.raises(KeyError):
        library.get(bad)
    with pytest.raises(KeyError):
        library.delete(bad)


def test_duplicate_is_a_new_plan_with_a_free_name():
    a = library.save(_plan(), "Backend")
    b = library.duplicate(a["library"]["id"])
    c = library.duplicate(a["library"]["id"])
    assert b["library"]["name"] == "Backend (copy)"
    assert c["library"]["name"] == "Backend (copy 2)"
    assert len({a["library"]["id"], b["library"]["id"], c["library"]["id"]}) == 3
    assert b["plan"] == a["plan"]
    assert b["library"]["last_used"] is None


def test_a_copy_of_a_long_name_stays_within_the_limit():
    a = library.save(_plan(), "x" * 80)
    assert library.duplicate(a["library"]["id"])["library"]["name"] == "x" * 73 + " (copy)"


def test_delete_removes_the_file():
    a = library.save(_plan(), "Backend")["library"]["id"]
    library.delete(a)
    assert library.entries() == []
    with pytest.raises(KeyError):
        library.delete(a)


def test_the_most_recently_used_or_saved_plan_comes_first(clock):
    a = library.save(_plan(), "A")["library"]["id"]
    library.save(_plan(), "B")
    assert [e["name"] for e in library.entries()] == ["B", "A"]
    library.mark_used(a)
    assert [e["name"] for e in library.entries()] == ["A", "B"]
    assert library.get(a)["library"]["last_used"] == "2026-12-10T02:00:00+00:00"


def test_a_file_that_cannot_be_read_does_not_hide_the_rest():
    library.save(_plan(), "Backend")
    (library.PLANS / "broken-20261210-000000.json").write_text("{", encoding="utf-8")
    (library.PLANS / "empty-20261210-000000.json").write_text("{}", encoding="utf-8")
    (library.PLANS / "Not An Id.json").write_text("{}", encoding="utf-8")
    assert [e["name"] for e in library.entries()] == ["Backend"]


def test_export_holds_the_questions_and_what_was_ticked():
    record = library.mark_used(library.save(_plan(), "Backend: v2?")["library"]["id"])
    name, text = library.export(record["library"]["id"])
    assert name == "Backend- v2-.mockingbird-plan.json"
    whole = json.loads(text)
    assert "last_used" not in whole["library"]
    assert whole["plan"]["job_description"]["text"].startswith("Backend engineer")
    assert whole["plan"]["role_notes"] == "Hours: 9 to 5."

    _, text = library.export(record["library"]["id"], description=False, notes=False)
    bare = json.loads(text)
    assert "job_description" not in bare["plan"] and "role_notes" not in bare["plan"]
    # The written question's line from the description would leak it.
    assert [r["duty"] for r in bare["plan"]["generated"]] == [""]
    assert bare["plan"]["phases"] == whole["plan"]["phases"]


def test_an_export_imports_as_a_new_plan():
    a = library.save(_plan(), "Backend")
    _, text = library.export(a["library"]["id"])
    b = library.import_plan(text.encode("utf-8"))
    assert b["library"]["id"] != a["library"]["id"]
    assert b["library"]["name"] == "Backend (imported)"
    assert b["plan"] == a["plan"]
    library.delete(a["library"]["id"])
    c = library.import_plan(text.encode("utf-8-sig"))
    assert c["library"]["name"] == "Backend"


def test_an_imported_plan_is_frozen_even_if_the_file_was_not():
    whole = {"format": "mockingbird-plan", "version": 1, "library": {"name": "Shared"},
             "plan": _plan()}
    got = library.import_plan(json.dumps(whole).encode("utf-8"))
    assert got["plan"]["generated"][0]["frozen"] is True


def test_an_imported_file_with_no_name_takes_the_plans_label():
    plan = _plan()
    got = library.import_plan(json.dumps(
        {"format": "mockingbird-plan", "version": 1, "plan": plan}).encode("utf-8"))
    assert got["library"]["name"] == plan["label"]


def _file(**changes) -> bytes:
    whole = {"format": "mockingbird-plan", "version": 1, "library": {"name": "X"},
             "plan": _plan()}
    whole.update(changes)
    return json.dumps(whole).encode("utf-8")


def _with_plan(**changes) -> bytes:
    plan = _plan()
    plan.update(changes)
    return _file(plan=plan)


@pytest.mark.parametrize("data, says", [pytest.param(d, s, id=s) for d, s in [
    (b"\xff\xfe not text", "not JSON"),
    (b"[1, 2]", "not a Mockingbird plan"),
    (_file(format="something-else"), "not a Mockingbird plan"),
    (_file(version=2), "newer Mockingbird"),
    (_file(version="1"), "no version"),
    (_file(plan=None), "holds no plan"),
    (_with_plan(phases=[]), "no rounds"),
    (_with_plan(field="astronomy"), "does not know"),
    (_with_plan(job_description="a string"), "not text"),
    (_with_plan(generated={"a": 1}), "not a list"),
    (_with_plan(notes={"a": 1}), "notes are not text"),
    (_with_plan(role_notes="word " * 1001), "limit is 1000"),
    (b" " * (2 * 1024 * 1024 + 1), "at most 2 MB"),
]])
def test_import_refuses_what_is_not_a_usable_plan(data, says):
    with pytest.raises(ValueError, match=says):
        library.import_plan(data)
    assert library.entries() == []


def test_a_round_that_is_not_a_list_of_questions_is_refused():
    plan = _plan()
    plan["phases"][1]["questions"] = [1, 2]
    with pytest.raises(ValueError, match="not a list of questions"):
        library.import_plan(_file(plan=plan))


@pytest.mark.parametrize("path", sorted(CONFIG.glob("interview_*.json")),
                         ids=lambda p: p.stem)
def test_every_shipped_plan_saves_and_reads_back_unchanged(path):
    """A 1.2 plan has no `field`, `role_notes` or `library` and must not need them. Only its
    notes change, from a list of lines to the one string a draft holds."""
    plan = json.loads(path.read_text(encoding="utf-8"))
    record = library.save(plan, path.stem)
    assert library.get(record["library"]["id"])["plan"] == dict(plan,
                                                                notes=" ".join(plan["notes"]))
