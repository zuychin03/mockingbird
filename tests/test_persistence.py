"""Section 8's three files, read back rather than merely written.

`session.py` records why local files were chosen: the reference project lost every completed
interview for the life of a feature to a silent body-size limit. Nothing in this repo read a
transcript back either, so the same class of failure -- writes that succeed and produce
unusable data -- would have been just as invisible here.

Every test below round-trips: write with the real runner, re-read from disk, compare.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import session  # noqa: E402
from app.runner import Runner  # noqa: E402
from test_runner import PLAN, ScriptedProvider, d  # noqa: E402


def played(decisions, utterances, tmp_path):
    session.SESSIONS = tmp_path / "sessions"
    state = session.new_session(PLAN)
    r = Runner(ScriptedProvider(decisions), PLAN, state)

    async def go():
        await r.ask()
        for u in utterances:
            out = await r.submit(u)
            if out.closed_question and not r.done:
                await r.ask()

    asyncio.run(go())
    session.checkpoint(state)
    return state


def full(tmp_path):
    return played([d("probe", "More?"), d("advance", "Thanks."), d("advance", "Good.")],
                  ["short", "fuller", "the second answer"], tmp_path)


def read(state, name):
    return json.loads((state.dir / name).read_text(encoding="utf-8"))


def test_transcript_round_trips_every_turn(tmp_path):
    state = full(tmp_path)
    turns = read(state, "transcript.json")["turns"]
    assert len(turns) == len(state.turns) == 3
    for saved, live in zip(turns, state.turns):
        assert saved["utterance"] == live.utterance
        assert saved["act"] == live.act
        assert saved["say"] == live.say
        assert saved["guards"] == live.guards


def test_the_utterances_survive_verbatim(tmp_path):
    """Scoring happens against these later. A lossy write is a silently wrong score."""
    state = full(tmp_path)
    turns = read(state, "transcript.json")["turns"]
    assert [t["utterance"] for t in turns] == ["short", "fuller", "the second answer"]


def test_session_file_carries_status_and_the_plan_snapshot(tmp_path):
    state = full(tmp_path)
    meta = read(state, "session.json")
    assert meta["session_id"] == state.session_id
    assert meta["turn_count"] == 3
    assert meta["status"] == state.status
    assert meta["plan_snapshot"] == PLAN, "editing a plan must not rewrite past sessions"
    assert len(meta["questions"]) == len(state.questions)


def test_every_decision_line_is_independently_parseable(tmp_path):
    """One truncated line must not cost the other turns -- that is why it is jsonl."""
    state = full(tmp_path)
    lines = (state.dir / "decisions.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    for line in lines:
        rec = json.loads(line)
        assert rec["prompt"] and rec["act"]
        assert "wall_ms" in rec and "prompt_tokens" in rec


def test_the_prompt_is_stored_so_a_turn_can_be_replayed(tmp_path):
    state = full(tmp_path)
    first = json.loads(
        (state.dir / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert PLAN["phases"][0]["questions"][0] in first["prompt"]
    assert "short" in first["prompt"], "the utterance must be in the prompt to replay it"


def test_a_checkpoint_overwrites_rather_than_appends(tmp_path):
    """Called at every question boundary, so a growing file would be a slow leak."""
    state = full(tmp_path)
    before = (state.dir / "transcript.json").read_text(encoding="utf-8")
    session.checkpoint(state)
    session.checkpoint(state)
    assert (state.dir / "transcript.json").read_text(encoding="utf-8") == before


def test_files_are_written_with_lf_endings(tmp_path):
    """These are diffed in review and read on other machines."""
    state = full(tmp_path)
    for name in ("session.json", "transcript.json", "decisions.jsonl"):
        assert b"\r\n" not in (state.dir / name).read_bytes(), name


def test_a_write_is_swapped_in_whole_and_leaves_no_temporary_file(tmp_path):
    p = tmp_path / "w" / "s.json"
    p.parent.mkdir()
    p.write_text("old", encoding="utf-8")
    session.write_atomic(p, "new\nline\n")
    assert p.read_bytes() == b"new\nline\n"
    assert [x.name for x in p.parent.iterdir()] == ["s.json"]


def test_a_swap_refused_while_a_reader_holds_the_file_is_retried(tmp_path, monkeypatch):
    """Windows refuses the swap while any handle has the target open (WinError 5)."""
    p, real, tries = tmp_path / "w" / "s.json", os.replace, []

    def busy_twice(src, dst):
        tries.append(dst)
        if len(tries) < 3:
            raise PermissionError(5, "Access is denied")
        real(src, dst)

    monkeypatch.setattr(session.os, "replace", busy_twice)
    monkeypatch.setattr(session.time, "sleep", lambda s: None)
    session.write_atomic(p, "x")
    assert p.read_text(encoding="utf-8") == "x" and len(tries) == 3
    assert [x.name for x in p.parent.iterdir()] == ["s.json"]


def test_a_swap_that_never_succeeds_raises_and_leaves_nothing_behind(tmp_path, monkeypatch):
    def busy(src, dst):
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(session.os, "replace", busy)
    monkeypatch.setattr(session.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        session.write_atomic(tmp_path / "w" / "s.json", "x")
    assert list((tmp_path / "w").iterdir()) == []


# ------------------------- the live harness's own state (log 8.19)
def test_the_snapshot_saves_every_field_the_runner_carries():
    """`focus_used` was missed, so a live session silently lost the focus rotation every turn
    while it worked in-process. The next added field must not be able to do that.

    The snapshot moved from `tools/live_candidate.py` into `app/resume.py` when the HTTP
    surface needed it too. This reads the module's own declared field lists rather than
    scanning its source: the first repointed version matched every quoted word in the file,
    so a field named only in a comment counted as persisted and the check passed vacuously.

    It stays a STATIC check over `Runner.__init__`, complementing the runtime sweep in
    `test_resume.py`. This one sees a field assigned in `__init__` and never touched again,
    which an instance sweep of a mid-session runner can miss.
    """
    import ast
    import inspect
    import textwrap
    from app import resume
    from app.runner import Runner

    saved = set(resume.FIELDS) | set(resume.SET_FIELDS) | {
        # Handled by name in `snapshot`/`restore` because they need converting.
        "last_probe",
    }

    tree = ast.parse(textwrap.dedent(inspect.getsource(Runner.__init__)))
    attrs = {n.attr for n in ast.walk(tree)
             if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)}

    # Rebuilt from the plan or the provider on every restore, so they carry nothing.
    # `_pending` is an in-flight extraction task and MUST NOT cross a process boundary --
    # `settle()` is what makes its result durable, as `seen` and `stalls`.
    # `max_say_words` is fixed product configuration, not turn state.
    # `similarity` is a capability handle like `observe_fn`, not turn state: it is rebuilt from
    # whether the optional embedding model answers, which is a property of the machine rather
    # than of the interview, and persisting a function reference across a process is meaningless.
    # `_audio` is an argument to `submit` in all but name: it is set at the top of that call
    # and read by `_dispatch` inside it, and a later turn that read it would be attaching the
    # wrong recording, so persisting it would be the bug rather than the fix. `_heard` is the
    # same for what the recogniser made of that recording.
    # `detour` is the stage 5 corpus, rebuilt from the plan and a document on disk. Persisting
    # it would pin an edited policy page to whatever it said when the session started, and an
    # absent one is also FR-32's kill switch, which a snapshot must not be able to re-arm.
    # `system`, `speech_system`, `case_line`, `case_covered` and `field` are the plan field's,
    # derived from the plan.
    # `fit_fn` is a capability handle like `observe_fn`.
    # `_extracted` is reset at the top of `submit` and read by `_observe_later` in that call.
    rebuilt = {"provider", "plan", "state", "questions", "history", "pace",
               "observe_fn", "fit_fn", "_pending", "max_say_words", "similarity", "_audio", "_heard",
               "detour", "system", "speech_system", "case_line", "case_covered", "field",
               "_extracted"}
    missing = attrs - rebuilt - saved
    assert not missing, "app/resume.py does not persist: %s" % sorted(missing)


# ------------------------- source hygiene (log 5, 8.18, 9.7)
def _sources(root):
    """app, tests AND tools: the fourth occurrence of this bug was in `tools/`, which an
    earlier version of this check did not look at."""
    return [f for d in ("app", "tests", "tools") for f in (root / d).rglob("*.py")
            if "__pycache__" not in f.parts]

def test_no_source_file_contains_a_stray_control_byte():
    """Three times now, a shell heredoc has eaten one level of escaping and written a literal
    control byte where an escape was meant: a NUL for a null, a BACKSPACE (0x08) where a regex
    word boundary was intended -- which made the pattern silently match nothing -- and a real
    newline inside a string literal. The first two are INVISIBLE IN A DIFF and the code still
    imports, so nothing catches them but their behaviour.
    """
    root = Path(__file__).resolve().parent.parent
    allowed = {9, 10}                       # tab, newline
    bad = []
    for f in _sources(root):
        for c in set(f.read_bytes()):
            if c < 32 and c not in allowed:
                bad.append("%s: 0x%02x" % (f.relative_to(root), c))
    assert not bad, bad


def test_no_source_file_has_windows_line_endings():
    root = Path(__file__).resolve().parent.parent
    crlf = bytes([13, 10])
    bad = [str(f.relative_to(root)) for f in _sources(root) if crlf in f.read_bytes()]
    assert not bad, bad


def test_the_application_package_does_not_reach_outside_itself_for_imports():
    """`app/focus.py` and `app/observe.py` imported `depth_signals` by pushing `tools/` onto
    `sys.path`, so the module resolved only once something else had already done it. The full
    suite passed and `pytest tests/test_guards.py` alone did not, which is the failure mode
    where a green run stops being evidence.
    """
    root = Path(__file__).resolve().parent.parent
    bad = [str(f.relative_to(root)) for f in (root / "app").rglob("*.py")
           if "__pycache__" not in f.parts and "sys.path" in f.read_text(encoding="utf-8")]
    assert not bad, "product code mutates sys.path: %s" % bad
