"""Role notes on the plan page (V1.3 P5 steps 1 and 2): saving them with the plan, and reading
them from a file. The interviewer's use of them is `test_detour.py`'s."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("fastapi", reason="the web extra is optional; app/ never imports it")
from fastapi.testclient import TestClient  # noqa: E402

from api import main as api, notes  # noqa: E402
from app import detour, library, review  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "notes"
NOTES = "# The team\n\nFive engineers build the payments API.\n\n## Salary [cannot answer]\n\nAsk HR."


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DRAFT", tmp_path / "draft.json")
    monkeypatch.setattr(api, "CURRENT", tmp_path / "current.json")
    return TestClient(api.app)


def _stock(client) -> dict:
    r = client.post("/api/plan/from-stock", json={"kind": "mixed"})
    assert r.status_code == 200, r.text
    return r.json()


def _notes(client, text: str):
    return client.put("/api/plan/notes", json={"text": text})


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


# --- saving -------------------------------------------------------------------------------------

def test_notes_are_saved_with_the_draft(client):
    _stock(client)
    r = _notes(client, NOTES)
    assert r.status_code == 200, r.text
    assert r.json()["role_notes"] == NOTES
    assert r.json()["notes_cap"] == {"words": detour.NOTES_CAP_WORDS,
                                     "chars": review.NOTES_CAP_CHARS}
    assert client.get("/api/plan").json()["role_notes"] == NOTES


def test_notes_are_trimmed_and_given_lf_endings(client):
    _stock(client)
    got = _notes(client, "\r\n  Hours: 9 to 5.\r\nHybrid.\r\n\r\n").json()["role_notes"]
    assert got == "Hours: 9 to 5.\nHybrid."


def test_empty_notes_take_the_key_away(client):
    _stock(client)
    _notes(client, NOTES)
    assert _notes(client, "   \n").json()["role_notes"] is None
    raw = json.loads(api.DRAFT.read_text(encoding="utf-8"))
    assert "role_notes" not in raw["plan"]


def test_notes_over_the_word_cap_are_refused_and_the_draft_kept(client):
    _stock(client)
    _notes(client, NOTES)
    r = _notes(client, "word " * (detour.NOTES_CAP_WORDS + 1))
    assert r.status_code == 400
    assert "1001 words; the limit is 1000" in r.json()["detail"]
    assert client.get("/api/plan").json()["role_notes"] == NOTES


def test_notes_over_the_character_cap_are_refused(client):
    _stock(client)
    r = _notes(client, "x" * (review.NOTES_CAP_CHARS + 1))
    assert r.status_code == 400 and "characters; the limit is" in r.json()["detail"]


def test_notes_must_be_text(client):
    _stock(client)
    assert client.put("/api/plan/notes", json={"text": ["a"]}).status_code in (400, 422)


def test_notes_need_a_draft(client):
    assert _notes(client, NOTES).status_code == 404


def test_another_site_cannot_write_notes(client):
    _stock(client)
    r = client.put("/api/plan/notes", json={"text": NOTES},
                   headers={"Origin": "https://example.com"})
    assert r.status_code == 403


def test_notes_reach_the_saved_plan(client, tmp_path):
    _stock(client)
    _notes(client, NOTES)
    target = tmp_path / "reviewed.json"
    review.save(api._draft(), target)
    assert json.loads(target.read_text(encoding="utf-8"))["role_notes"] == NOTES


def test_notes_reach_the_library_its_copies_and_the_current_plan(client):
    _stock(client)
    _notes(client, NOTES)
    r = client.post("/api/library", json={"name": "With notes", "mode": "new"})
    assert r.status_code == 200, r.text
    plan_id = r.json()["library"]["id"]
    assert library.get(plan_id)["plan"]["role_notes"] == NOTES
    assert next(e for e in library.entries() if e["id"] == plan_id)["notes"] is True
    copy = client.post("/api/library/%s/duplicate" % plan_id).json()["id"]
    assert library.get(copy)["plan"]["role_notes"] == NOTES
    without = client.get("/api/library/%s/export?description=1&notes=0" % plan_id).json()
    assert "role_notes" not in without["plan"]
    assert client.post("/api/library/%s/use" % plan_id).status_code == 200
    assert json.loads(api.CURRENT.read_text(encoding="utf-8"))["role_notes"] == NOTES


def test_a_notes_edit_leaves_the_library_plan_unsaved(client):
    _stock(client)
    client.post("/api/library", json={"name": "Notes later", "mode": "new"})
    assert client.get("/api/library").json()["draft"]["unsaved"] is False
    _notes(client, NOTES)
    assert client.get("/api/library").json()["draft"]["unsaved"] is True
    client.post("/api/library", json={"name": "Notes later", "mode": "update"})
    assert client.get("/api/library").json()["draft"]["unsaved"] is False


def test_with_notes_keeps_a_draft_without_any():
    d = review.Draft(plan={"phases": []}, bank=None)
    assert review.with_notes(d, None) is d and review.with_notes(d, "") is d


# --- reading a file -----------------------------------------------------------------------------

def test_a_pdf_is_read_page_by_page_with_its_headings_marked():
    text = notes.extract("Role notes.PDF", _fixture("role_notes.pdf"))
    assert text.startswith("## The team\n\nFive engineers build the payments API in Sydney.\n"
                           "You would report to Priya")
    assert text.endswith("\n\n## Learning budget\n\n"
                         "Each engineer has a learning budget of $1,500 a year.")


def test_a_pdf_heading_is_not_read_aloud_with_its_paragraph():
    text = notes.extract("notes.pdf", _fixture("role_notes.pdf"))
    budget = [p for p in detour._split(detour.NOTES_DOC, text, window=True)
              if p.title == "Learning budget"]
    assert [p.text for p in budget] == ["Each engineer has a learning budget of $1,500 a year."]


@pytest.mark.parametrize("text", [
    "Five engineers build the payments\nAPI in Sydney.",          # a wrapped sentence
    "Location: Sydney\nHybrid, three days in the office each week.",
    "Skills we look for in this role\nPython\nGo\nKubernetes",      # a list of short lines
    "Benefits for everyone on the team\n- Gym\n- Parking",
    "About us and what we do here\nwe build things for hospitals.",
    "We hire across Australia.\nTeam\n",                       # nothing after it
], ids=["wrapped", "colon", "short-list", "bullets", "lowercase-next", "last-line"])
def test_pdf_lines_that_are_not_headings_stay_as_they_are(text):
    assert notes.pdf_headings(text) == text


def test_a_printed_job_pack_keeps_its_headings_and_plain_letters():
    """`job_pack_edge.pdf` is `job_pack_edge.html` printed by Edge on 13/12 (A4, Calibri): real
    fonts, wrapped paragraphs, unbulleted lists, a two-column block, a table across the page
    break and an address. Calibri gave "\ufb01nance" and "o\ufb03ce" before plain_letters."""
    text = notes.extract("Job pack.pdf", _fixture("job_pack_edge.pdf"))
    assert [l for l in text.split("\n") if l.startswith("#")] == [
        "## Senior Backend Engineer", "## About Harbourline", "## The role", "## What you will do",
        "## About you", "## Benefits", "## Where we work", "## Harbourline Payments",
        "## How to apply"]
    assert "Interview process" in text and "## Interview process" not in text   # above a table
    assert not any(l.startswith("#") and any(c.isdigit() for c in l) for l in text.split("\n"))
    assert "reconciliation reports finance depends on" in text and "office" in text
    assert not any("\ufb00" <= c <= "\ufb06" for c in text)


def test_a_printed_job_pack_reads_its_lists_as_items():
    text = notes.extract("Job pack.pdf", _fixture("job_pack_edge.pdf"))
    assert ("## Benefits\n\n- A learning budget of $2,000 a year and two study days\n"
            "- Sixteen weeks of paid parental leave for any parent\n"
            "- Hybrid work: Tuesday to Thursday in the office\n") in text
    assert "- Work with finance on reconciliation and audit requests\n\n## About you" in text
    # A sentence wrapped in the two-column block is not split into items.
    assert "Reports to Mei Tanaka, Head of Platform\nEngineering." in text
    assert "Stack Go, Postgres, Kafka and Terraform on\nAWS." in text
    budget = [p.text for p in detour._split(detour.NOTES_DOC, text, window=True)
              if p.title == "Benefits"][0]
    assert budget.startswith("A learning budget of $2,000 a year and two study days. Sixteen")


@pytest.mark.parametrize("text, want", [
    ("Design and ship changes\nLead incident reviews\nMentor two engineers",
     "- Design and ship changes\n- Lead incident reviews\n- Mentor two engineers"),
    # the last item of a run, before a blank line
    ("Gym\nParking\n\nWe also pay for lunch.", "- Gym\n- Parking\n\nWe also pay for lunch."),
    # a sentence wrapped in a narrow column
    ("Reports to Mei Tanaka, Head of Platform\nEngineering.",
     "Reports to Mei Tanaka, Head of Platform\nEngineering."),
    ("Stack Go and Terraform on\nAWS with Postgres.", "Stack Go and Terraform on\nAWS with Postgres."),
    ("Team size Nine engineers, two product\nmanagers and a designer.",
     "Team size Nine engineers, two product\nmanagers and a designer."),
], ids=["run", "last-of-run", "wrapped-narrow", "joining-word", "lowercase-next"])
def test_pdf_list_lines(text, want):
    assert notes.pdf_lists(text) == want


def test_a_wrapped_paragraph_line_is_not_a_list_item():
    text = ("You will own the settlement service, which moves money from card schemes into the "
            "merchant accounts\nEvery night it runs for an hour.")
    assert notes.pdf_lists(text) == text


def test_ligatures_pasted_into_the_box_are_saved_as_letters(client):
    _stock(client)
    got = _notes(client, "Our o\ufb03ce is near Central. \ufb01nance signs o\ufb00.").json()
    assert got["role_notes"] == "Our office is near Central. finance signs off."


def test_a_pdf_heading_after_a_list_item_or_a_table_row():
    text = ("Design and ship changes to the settlement and refunds services\nAbout you\n"
            "You have built and run backend services that handle money.\n"
            "Values conversation Mei Tanaka 45 minutes\nHow to apply\n"
            "Send your CV and a short note about a system you are proud of.")
    assert notes.pdf_headings(text) == (
        "Design and ship changes to the settlement and refunds services\n\n## About you\n\n"
        "You have built and run backend services that handle money.\n"
        "Values conversation Mei Tanaka 45 minutes\n\n## How to apply\n\n"
        "Send your CV and a short note about a system you are proud of.")


@pytest.mark.parametrize("line", ["Recruiter call Talent team 30 minutes", "Level 7 Broadway",
                                  "Ultimo NSW 2007"])
def test_a_line_with_digits_is_never_a_pdf_heading(line):
    text = "The office is in the city and easy to reach by train.\n%s\nSee you there soon." % line
    assert notes.pdf_headings(text) == text


def test_a_pdf_heading_after_a_finished_sentence():
    text = ("The role sits in the platform group and works closely with product.\nOn call\n"
            "You join the roster after three months, then every sixth week.")
    assert notes.pdf_headings(text) == (
        "The role sits in the platform group and works closely with product.\n\n## On call\n\n"
        "You join the roster after three months, then every sixth week.")


def test_a_docx_keeps_headings_lists_and_tables():
    text = notes.extract("notes.docx", _fixture("role_notes.docx"))
    assert text.startswith("# Backend Engineer\n\n# The team\n\nFive engineers")
    assert "- Hybrid: three days in the office.\n- Two days at home." in text
    assert "## Salary [cannot answer]\n\nPay is discussed with the recruiter." in text
    assert "Stage | Who\nSecond round | Priya and a senior engineer" in text


def test_a_docx_heading_marks_a_section_the_reader_declines():
    text = notes.extract("notes.docx", _fixture("role_notes.docx"))
    passages = detour._split(detour.NOTES_DOC, text, window=True)
    salary = [p for p in passages if p.title == "Salary"]
    assert salary and all(p.decline for p in salary)
    assert any(p.title == "The team" and not p.decline for p in passages)


def test_a_scan_is_refused_with_what_to_do():
    with pytest.raises(ValueError, match="looks like a scan. Copy the text in"):
        notes.extract("scan.pdf", _fixture("scan.pdf"))


def test_a_password_protected_pdf_is_refused():
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(100, 100)
    w.encrypt(user_password="pw", owner_password="pw", algorithm="RC4-128")
    buf = io.BytesIO()
    w.write(buf)
    with pytest.raises(ValueError, match="password-protected"):
        notes.extract("locked.pdf", buf.getvalue())


def test_a_long_pdf_is_refused(monkeypatch):
    monkeypatch.setattr(notes, "MAX_PAGES", 1)
    with pytest.raises(ValueError, match="has 2 pages"):
        notes.extract("notes.pdf", _fixture("role_notes.pdf"))


@pytest.mark.parametrize("name, data, words", [
    ("notes.pdf", b"%PDF-1.4 not really", "PDF couldn't be read"),
    ("notes.docx", b"PK not a zip", "Word file couldn't be read"),
    ("notes.doc", b"\xd0\xcf\x11\xe0", "old Word .doc file can't be read"),
    ("notes.rtf", b"{\\rtf1}", ".rtf files can't be read"),
    ("notes", b"text", "Those files can't be read"),
    ("notes.txt", b"", "empty"),
], ids=["bad-pdf", "bad-docx", "doc", "rtf", "no-extension", "empty"])
def test_files_that_cannot_be_read_say_so(name, data, words):
    with pytest.raises(ValueError, match=words):
        notes.extract(name, data)


def test_a_large_file_is_refused(monkeypatch):
    monkeypatch.setattr(notes, "MAX_BYTES", 10)
    with pytest.raises(ValueError, match="the limit is"):
        notes.extract("notes.txt", b"x" * 11)


def test_text_files_are_utf8_or_windows_1252():
    assert notes.extract("a.md", "﻿# Café\r\n\r\n\r\n\r\nNotes.  ".encode("utf-8")) \
        == "# Café\n\nNotes."
    assert notes.extract("a.txt", "Café".encode("cp1252")) == "Café"
    with pytest.raises(ValueError, match="isn't readable text"):
        notes.extract("a.txt", b"\x81\x8d\x8f\x90")


def test_the_route_returns_the_text_and_its_words(client):
    r = client.post("/api/notes/extract?name=role_notes.docx", content=_fixture("role_notes.docx"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["text"].startswith("# Backend Engineer")
    assert body["words"] == len(body["text"].split())
    assert not api.DRAFT.exists()


def test_the_route_refuses_with_the_reason(client):
    r = client.post("/api/notes/extract?name=old.doc", content=b"\xd0\xcf\x11\xe0")
    assert r.status_code == 400 and "save it as .docx" in r.json()["detail"].lower()


def test_the_route_refuses_a_large_body_before_reading_it(client, monkeypatch):
    monkeypatch.setattr(notes, "MAX_BYTES", 4)
    r = client.post("/api/notes/extract?name=a.txt", content=b"12345")
    assert r.status_code == 400 and "larger than" in r.json()["detail"]
