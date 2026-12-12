"""The plan library over HTTP (V1.3 P4 step 2). The rules are `app/library.py`'s; these check
the routes reach them, keep the draft's link true, and leave 1.2 files loading as before."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("fastapi", reason="the web extra is optional; app/ never imports it")
from fastapi.testclient import TestClient  # noqa: E402

from api import main as api  # noqa: E402
from app import library, review, session as sess  # noqa: E402
from test_library import _plan  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DRAFT", tmp_path / "draft.json")
    monkeypatch.setattr(api, "CURRENT", tmp_path / "current.json")
    return TestClient(api.app)


def _stock(client, kind="mixed") -> dict:
    r = client.post("/api/plan/from-stock", json={"kind": kind})
    assert r.status_code == 200, r.text
    return r.json()


def _questions(state: dict) -> list[str]:
    return [q["text"] for ph in state["phases"] for q in ph["questions"]]


def test_an_empty_library(client):
    assert client.get("/api/library").json() == {"plans": [], "draft": None}


def test_the_draft_saves_to_the_library_and_links_to_it(client):
    before = _stock(client)
    assert before["library"] is None
    got = client.post("/api/library", json={"name": "Mixed practice"})
    assert got.status_code == 200, got.text
    link = got.json()["library"]
    assert link["name"] == "Mixed practice"
    assert client.get("/api/plan").json()["library"] == link
    [entry] = client.get("/api/library").json()["plans"]
    assert entry["id"] == link["id"] and entry["questions"] == len(_questions(before))
    assert "library" not in library.get(link["id"])["plan"]


def test_update_needs_a_draft_that_came_from_the_library(client):
    _stock(client)
    got = client.post("/api/library", json={"name": "X", "mode": "update"})
    assert got.status_code == 400 and "new one" in got.json()["detail"]
    assert client.post("/api/library", json={"name": "X", "mode": "other"}).status_code == 400


def test_update_writes_over_the_plan_the_draft_came_from(client):
    _stock(client)
    link = client.post("/api/library", json={"name": "Mixed"}).json()["library"]
    client.post("/api/plan/behavioural_core/questions",
                json={"text": "Tell me about a deadline you moved."})
    got = client.post("/api/library", json={"name": "Mixed", "mode": "update"})
    assert got.status_code == 200, got.text
    assert got.json()["library"]["id"] == link["id"]
    saved = library.get(link["id"])["plan"]
    assert "Tell me about a deadline you moved." in [q for ph in saved["phases"]
                                                     for q in ph["questions"]]
    assert len(client.get("/api/library").json()["plans"]) == 1


def test_a_taken_name_is_a_400_with_the_reason(client):
    _stock(client)
    client.post("/api/library", json={"name": "Mixed"})
    got = client.post("/api/library", json={"name": "mixed"})
    assert got.status_code == 400 and "already has a plan" in got.json()["detail"]


def test_opening_replaces_the_draft_with_the_library_plan(client):
    _stock(client, "mixed")
    saved = client.post("/api/library", json={"name": "Mixed"}).json()
    _stock(client, "technical")
    opened = client.post("/api/library/%s/open" % saved["library"]["id"])
    assert opened.status_code == 200, opened.text
    assert _questions(opened.json()) == _questions(saved)
    assert opened.json()["library"] == saved["library"]
    assert client.post("/api/library/nope-20261210-000000/open").status_code == 404


def test_written_questions_open_frozen(client):
    """D13: Replace needs the model and would change the reviewed set."""
    record = library.save(_plan(), "Backend")
    opened = client.post("/api/library/%s/open" % record["library"]["id"]).json()
    assert [g["frozen"] for g in opened["generated"]] == [True]
    for route in ("replace", "bank"):
        got = client.post("/api/plan/generated/0/%s" % route)
        assert got.status_code == 400 and "saved to the library" in got.json()["detail"]
    assert client.post("/api/plan/generated/0/keep").status_code == 200


def test_use_writes_the_current_plan_linked_to_the_library(client):
    record = library.save(_plan(), "Backend")
    got = client.post("/api/library/%s/use" % record["library"]["id"])
    assert got.json() == {"plan_path": "data/interview_reviewed.json"}
    current = sess.load_plan(api.CURRENT)
    assert current["library"] == {"id": record["library"]["id"], "name": "Backend"}
    assert current["role_notes"] == "Hours: 9 to 5."


def test_rename_and_delete_keep_the_drafts_link_true(client):
    _stock(client)
    link = client.post("/api/library", json={"name": "Mixed"}).json()["library"]
    got = client.put("/api/library/%s" % link["id"], json={"name": "Mixed, short"})
    assert [e["name"] for e in got.json()["plans"]] == ["Mixed, short"]
    assert client.get("/api/plan").json()["library"]["name"] == "Mixed, short"
    assert client.delete("/api/library/%s" % link["id"]).json()["plans"] == []
    assert client.get("/api/plan").json()["library"] is None
    assert client.delete("/api/library/%s" % link["id"]).status_code == 404


def test_rename_leaves_a_draft_linked_elsewhere_alone(client):
    other = library.save(_plan(), "Other")["library"]["id"]
    _stock(client)
    link = client.post("/api/library", json={"name": "Mixed"}).json()["library"]
    client.put("/api/library/%s" % other, json={"name": "Other 2"})
    client.delete("/api/library/%s" % other)
    assert client.get("/api/plan").json()["library"] == link


def test_duplicate_names_the_new_plan(client):
    a = library.save(_plan(), "Backend")["library"]["id"]
    got = client.post("/api/library/%s/duplicate" % a).json()
    assert got["id"] != a
    assert sorted(e["name"] for e in got["plans"]) == ["Backend", "Backend (copy)"]


def test_export_is_a_download_with_what_was_ticked(client):
    a = library.save(_plan(), "Kỹ sư: backend")["library"]["id"]
    got = client.get("/api/library/%s/export?description=0&notes=0" % a)
    assert got.status_code == 200
    name = "Kỹ sư- backend.mockingbird-plan.json"
    disposition = got.headers["content-disposition"]
    assert "filename*=UTF-8''%s" % quote(name) in disposition
    assert 'filename="K- s-- backend.mockingbird-plan.json"' in disposition
    body = got.json()
    assert "job_description" not in body["plan"] and "role_notes" not in body["plan"]
    whole = client.get("/api/library/%s/export" % a).json()
    assert whole["plan"]["role_notes"] == "Hours: 9 to 5."


def test_import_takes_the_raw_file(client):
    a = library.save(_plan(), "Backend")["library"]["id"]
    text = client.get("/api/library/%s/export" % a).content
    got = client.post("/api/library/import", content=text)
    assert got.status_code == 200, got.text
    names = {e["id"]: e["name"] for e in got.json()["plans"]}
    assert names[got.json()["id"]] == "Backend (imported)"
    bad = client.post("/api/library/import", content=b"not json")
    assert bad.status_code == 400 and "not a Mockingbird plan" in bad.json()["detail"]


def test_another_site_cannot_change_the_library(client):
    a = library.save(_plan(), "Backend")["library"]["id"]
    evil = {"origin": "https://evil.example"}
    assert client.delete("/api/library/%s" % a, headers=evil).status_code == 403
    assert client.post("/api/library/import", content=b"{}", headers=evil).status_code == 403
    assert len(library.entries()) == 1


def test_a_1_2_draft_loads_with_no_link_notes_or_frozen_rows(client, tmp_path):
    """A draft written before 1.3 has none of the new keys."""
    plan = json.loads((api.ROOT / "config" / "interview_swe_general.json")
                      .read_text(encoding="utf-8"))
    plan["notes"] = "Planned from the bank."      # a draft's notes are one string
    plan["generated"] = [{"phase": "behavioural_core", "text": plan["phases"][1]["questions"][0],
                          "duty": "d", "competency": "ownership", "fallback": "f?",
                          "model": "m", "kept": False}]
    api.DRAFT.write_text(json.dumps({"plan": plan, "gaps": [], "edited_from": {}}),
                         encoding="utf-8")
    got = client.get("/api/plan").json()
    assert got["library"] is None and got["role_notes"] is None
    assert [g["frozen"] for g in got["generated"]] == [False]


def _start(plan: dict, monkeypatch, tmp_path):
    """Start an interview over HTTP with a model that always moves on."""
    from app import contract
    from app.provider import Completion

    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    monkeypatch.setattr(api, "ROOT", tmp_path)
    monkeypatch.setattr(api, "LIVE", tmp_path / "live.json")
    monkeypatch.setattr(api.prov, "served_model",
                        lambda: {"id": api.prov.MODEL, "path": "models/" + api.prov.MODEL_FILE})
    monkeypatch.setattr(api.embed, "similarity", lambda a, b: None)
    monkeypatch.setattr(api, "_detour", lambda plan: [])
    monkeypatch.setattr(api, "_warm", lambda p, plan: None)

    class Model:
        def __init__(self, *a, **k):
            pass

        async def complete(self, system, user, schema=None, max_tokens=400,
                           enum_field=None, enum_values=None):
            if schema == contract.SPEECH_SCHEMA:
                return Completion(text=json.dumps({"say": ""}))
            return Completion(text=json.dumps({"act": "advance", "say": "", "ok": True,
                                               "ask": ""}))

    monkeypatch.setattr(api.prov, "LlamaServer", Model)
    with TestClient(api.app) as c:
        return c.post("/api/session/start", json={"plan_path": "plan.json"})


def test_an_interview_from_a_library_plan_marks_it_used(client, monkeypatch, tmp_path):
    record = library.save(_plan(), "Backend")
    started = _start(api._linked(record), monkeypatch, tmp_path)
    assert started.status_code == 200, started.text
    assert library.get(record["library"]["id"])["library"]["last_used"] is not None
    snapshot = json.loads(next((tmp_path / "sessions").glob("*/session.json"))
                          .read_text(encoding="utf-8"))["plan_snapshot"]
    assert snapshot["library"] == {"id": record["library"]["id"], "name": "Backend"}


def test_a_deleted_library_plan_does_not_stop_its_interview(client, monkeypatch, tmp_path):
    plan = api._linked(library.save(_plan(), "Backend"))
    library.delete(plan["library"]["id"])
    started = _start(plan, monkeypatch, tmp_path)
    assert started.status_code == 200, started.text
    assert library.entries() == []


def test_the_bank_panel_lists_what_a_round_could_hold(client):
    """Step 3: the round's shape and competencies, marked when already in the plan."""
    from app import bank as bank_mod
    from app.bank import Question

    state = _stock(client)
    asked = {q["text"] for ph in state["phases"] for q in ph["questions"]}
    d = review.read_draft(api.DRAFT, api._bank)
    mine = {c for c, p in d.bank.phase_affinity.items() if p == "behavioural_core"}
    proposal = Question(id="gen.test.1", text="Tell me about a rota you rebuilt.",
                        competencies=(sorted(mine)[0],), shape="star", source="generated",
                        status="proposed")
    review.write_draft(review.propose_into_bank(d, proposal), api.DRAFT)

    got = client.get("/api/bank?phase=behavioural_core").json()
    rows = got["questions"]
    assert rows and all(set(r["competencies"]) <= mine and r["competencies"] for r in rows)
    assert set(got["competencies"]) <= mine and got["levels"] == list(bank_mod.LEVELS)
    assert {r["text"] for r in rows if r["in_plan"]} == asked & {r["text"] for r in rows}
    [p] = [r for r in rows if r["id"] == "gen.test.1"]
    assert p["askable"] is False and p["reason"].startswith("Approve it first")

    fresh = next(r for r in rows if r["askable"] and not r["in_plan"])
    client.post("/api/plan/behavioural_core/from-bank", json={"question_id": fresh["id"]})
    again = client.get("/api/bank?phase=behavioural_core").json()["questions"]
    assert next(r for r in again if r["id"] == fresh["id"])["in_plan"] is True

    design = client.get("/api/bank?phase=design").json()["questions"]
    shapes = {q.id: q.shape for q in d.bank.questions}
    assert design and {shapes[r["id"]] for r in design} == {"design"}
    assert client.get("/api/bank?phase=warmup").status_code == 400


def test_report_exports_and_history_name_the_library_plan(client, monkeypatch, tmp_path):
    from app import export as export_mod, report as report_mod

    session = {"session_id": "20261210-090000-abcdef", "started_at": "2026-12-10T09:00:00",
               "status": "complete", "questions": [],
               "plan_snapshot": {"label": "Mixed", "field": "software",
                                 "library": {"id": "backend-20261210-080000",
                                             "name": "Backend"}}}
    info = report_mod.about(session)
    assert info["library"] == "Backend"
    assert report_mod.kind_of(info) == ("Software engineering interview, from the library plan "
                                        "“Backend”")
    assert export_mod.sidecar({}, session, [])["library"] == "Backend"
    plain = dict(session, plan_snapshot={"label": "Mixed"})
    assert report_mod.about(plain)["library"] is None
    assert report_mod.kind_of(report_mod.about(plain)) == "Software engineering interview"

    sessions = tmp_path / "history"
    (sessions / session["session_id"]).mkdir(parents=True)
    (sessions / session["session_id"] / "session.json").write_text(json.dumps(session),
                                                                    encoding="utf-8")
    monkeypatch.setattr(api, "SESSIONS", sessions)
    [row] = client.get("/api/sessions").json()
    assert row["library"] == "Backend"


def test_the_library_says_when_opening_would_lose_the_plan_pages_edits(client):
    """D12: the page asks first only when the draft is saved nowhere."""
    status = lambda: client.get("/api/library").json()["draft"]  # noqa: E731
    _stock(client)
    assert status()["unsaved"] is True
    d = review.read_draft(api.DRAFT, api._bank)
    api.CURRENT.write_text(json.dumps(review.reviewed_plan(d)), encoding="utf-8")
    assert status()["unsaved"] is False

    api.CURRENT.unlink()
    link = client.post("/api/library", json={"name": "Mixed"}).json()["library"]
    assert status() == {"label": d.plan["label"], "library": link, "unsaved": False}
    client.post("/api/plan/behavioural_core/questions/0/move", json={"to": 1})
    assert status()["unsaved"] is True
    client.post("/api/library", json={"name": "Mixed", "mode": "update"})
    assert status()["unsaved"] is False
    opened = client.post("/api/library/%s/open" % link["id"])
    assert opened.status_code == 200 and status()["unsaved"] is False
