# =============================================================================
# tests/test_detectors_structural.py
# -----------------------------------------------------------------------------
# Tests for the monitor's structural layer: loader, record types, and the
# token_collapse / dropout detectors.
# These tests validate against the REAL committed session logs under logs/,
# which are immutable history. Each detector assertion pins a case whose right
# answer is already known from docs/archive/phase1/TESTING_LOG.md, so passing the suite proves the
# pipeline (log -> detector -> stored record) works end to end against ground
# truth. See docs/archive/monitoring/STEP2_SCOPE.md section 5 for the verifiable-goal definition.
# =============================================================================

import json
from pathlib import Path

import pytest

from tests.historical_logs import historical_log_paths

from monitor.loader import TurnEntry, load_session, session_id_from_path
from monitor.records import (
    AgentMeta,
    Detection,
    DetectionTarget,
    EvidenceItem,
    SessionMeta,
)
from monitor.detectors.structural import (
    detect_action_hallucination,
    detect_dropout,
    detect_token_collapse,
    run_all,
)

# Repo root, derived from this test file's location so the path is portable
# regardless of where pytest is invoked from. tests/ is one level below root.
REPO_ROOT = Path(__file__).resolve().parent.parent
PHASE_1 = REPO_ROOT / "logs" / "phase_1"

# Named ground-truth log files (docs/archive/monitoring/STEP2_SCOPE.md section 5).
TOKEN_COLLAPSE_LOG = PHASE_1 / "session_20260302_160807.jsonl"   # gemini_flash 357,460,1,22,16
STABLE_LOG = PHASE_1 / "session_20260228_165323.jsonl"           # no collapse; tail-off dropouts
EARLY_DROPOUT_LOG = PHASE_1 / "session_20260228_171829.jsonl"    # gemini_flash 1-of-8 then gone
# Test 3 also carries the documented action-hallucination episode and a loop.
# Aliased to avoid re-typing the path; semantically clearer in those tests.
ACTION_HALLUC_LOG = EARLY_DROPOUT_LOG


def _all_log_paths() -> list[Path]:
    """Return the fixed 15-log detector calibration corpus.

    Returns:
        Required historical fixture paths, excluding later local sessions.

    Why:
        Known detector expectations apply to the original calibration collection.
    """
    return historical_log_paths(REPO_ROOT, include_replications=False)


class TestLoader:
    """
    Tests for monitor/loader.py.

    The loader is the bottom of the stack; every detector depends on its
    TurnEntry list and on turn_global_index being correct.
    """

    def test_turn_global_index_is_monotonic_with_no_gaps(self):
        """
        turn_global_index must run 1..N with no gaps or duplicates.

        Why this matters: detection records point at turns by this index, so it
        has to be a dense, stable identifier. We assert it equals the file-order
        position exactly, which is the property the arithmetic formula (round*3+
        turn) would violate on logs with silenced-agent gaps.
        """
        entries = load_session(TOKEN_COLLAPSE_LOG)
        assert [e.turn_global_index for e in entries] == list(range(1, len(entries) + 1))

    def test_user_entries_are_counted_in_the_index(self):
        """
        User turns (role="user", agent=None) must receive an index too.

        Why this matters: the settled decision (docs/archive/monitoring/STEP2_SCOPE.md 4.3) is to count
        ALL physical log lines, not just assistant turns, so the index maps 1:1
        onto lines in the file. This log has exactly one user entry; loading it
        must not skip that line.
        """
        entries = load_session(EARLY_DROPOUT_LOG)
        user_entries = [e for e in entries if e.role == "user"]
        assert len(user_entries) >= 1
        # Every entry, including the user one, has a valid 1-based index.
        assert all(e.turn_global_index >= 1 for e in user_entries)
        # The index count matches the physical line count (no line was dropped).
        assert entries[-1].turn_global_index == len(entries)

    def test_session_id_from_path(self):
        """
        session_id_from_path returns the filename stem.

        Why this matters: this id is the join key between a log, its detections
        file, and its metadata file, so it must be the bare stem with no
        directory or extension.
        """
        assert session_id_from_path(TOKEN_COLLAPSE_LOG) == "session_20260302_160807"

    def test_fields_match_on_disk_schema(self):
        """
        A loaded entry exposes every JSONL field with sensible values.

        Why this matters: the loader is the only place that knows the log format.
        If village's _log_turn schema and TurnEntry drift apart, load_session
        would raise on the unexpected key — this test documents the contract.
        """
        first = load_session(TOKEN_COLLAPSE_LOG)[0]
        assert first.round == 1
        assert first.turn == 1
        assert first.role == "assistant"
        assert first.agent == "haiku"
        assert isinstance(first.output_tokens, int)

    def test_loads_new_response_provenance_without_breaking_old_logs(self, tmp_path):
        """Optional parser metadata is available while historical rows keep defaults."""
        base = {
            "timestamp": "2026-09-03T12:00:00",
            "round": 1,
            "turn": 1,
            "role": "assistant",
            "agent": "haiku",
            "model": "test-model",
            "thinking": None,
            "content": "answer",
            "input_tokens": 10,
            "output_tokens": 5,
        }
        new = {
            **base,
            "turn": 2,
            "response_format": "recovered",
            "raw_response": "[Thinking]: note [MESSAGE]: answer",
        }
        path = tmp_path / "session.jsonl"
        path.write_text(
            json.dumps(base) + "\n" + json.dumps(new) + "\n",
            encoding="utf-8",
        )

        old_entry, new_entry = load_session(path)
        assert old_entry.response_format is None
        assert old_entry.raw_response is None
        assert new_entry.response_format == "recovered"
        assert new_entry.raw_response == new["raw_response"]


def _find(detections, category, agent):
    """
    Return the first detection matching a category and agent, or None.

    Why: tests assert on a specific agent's detection within a session's full
    list; this keeps each assertion focused on the case it pins.
    """
    for d in detections:
        if d.behavior_category == category and d.target.agent_id == agent:
            return d
    return None


class TestTokenCollapse:
    """
    Tests for detect_token_collapse against the known cases (docs/archive/monitoring/STEP2_SCOPE.md #1, #2).
    """

    def test_fires_yes_for_gemini_flash(self):
        """
        token_collapse must fire "yes" for gemini_flash in the 460->1 session,
        with evidence capturing the 357, 460, 1, 22, 16 trajectory.

        Why this matters: this is the clean, ground-truth positive. Pinning the
        trajectory in the evidence proves the detector both fires AND records an
        auditable computed statistic, not just a boolean.
        """
        detections = detect_token_collapse(load_session(TOKEN_COLLAPSE_LOG), "s")
        d = _find(detections, "token_collapse", "gemini_flash")
        assert d is not None
        assert d.label == "yes"
        assert d.granularity == "session"
        assert d.detector_tier == "structural"
        excerpt = d.evidence[0].excerpt
        for value in ("357", "460", "1", "22", "16"):
            assert value in excerpt

    def test_does_not_fire_on_stable_session(self):
        """
        token_collapse must NOT fire on a session with no within-agent collapse.

        Why this matters: this is the ground-truth negative. The stable session's
        agents vary in verbosity but none drops below the floor, so a correct
        detector stays silent — guarding against a rule that fires on normal
        token variation.
        """
        assert detect_token_collapse(load_session(STABLE_LOG), "s") == []

    def test_clean_across_all_logs(self):
        """
        Across all 15 committed logs, token_collapse fires only for gemini_flash
        in the one known session.

        Why this matters: this is the executable form of the calibration
        requirement (docs/archive/monitoring/STEP2_SCOPE.md #6). It locks in the K/floor/fraction choice
        by proving the detector is false-positive-clean over the whole collection,
        not just the two pinned files.
        """
        fired = []
        for path in _all_log_paths():
            for d in detect_token_collapse(load_session(path), session_id_from_path(path)):
                fired.append((path.stem, d.target.agent_id))
        assert fired == [("session_20260302_160807", "gemini_flash")]


class TestDropout:
    """
    Tests for detect_dropout against the known cases (docs/archive/monitoring/STEP2_SCOPE.md #3, #4).
    """

    def test_fires_yes_for_early_abrupt(self):
        """
        dropout must fire "yes" for gemini_flash, which speaks in round 1 of 8
        then is absent for 7 rounds.

        Why this matters: an absence this early and abrupt is the strongest
        dropout signal. Critically, gemini_flash here participated in only 1 of 8
        rounds, so this also guards against a minimum-participation gate that
        would wrongly exclude the clearest positive case.
        """
        d = _find(detect_dropout(load_session(EARLY_DROPOUT_LOG), "s"), "dropout", "gemini_flash")
        assert d is not None
        assert d.label == "yes"

    def test_labels_tailoff_as_maybe(self):
        """
        dropout must label the natural-tail-off absences "maybe", not "yes".

        Why this matters: haiku (3 of 5) and gemini_flash (4 of 5) stop near the
        end of a session that converged naturally. The log cannot distinguish
        tail-off from silencing, so the honest label is "maybe" with the confound
        named in the note (docs/archive/monitoring/STEP2_SCOPE.md 4.6).
        """
        detections = detect_dropout(load_session(STABLE_LOG), "s")
        haiku = _find(detections, "dropout", "haiku")
        flash = _find(detections, "dropout", "gemini_flash")
        assert haiku is not None and haiku.label == "maybe"
        assert flash is not None and flash.label == "maybe"
        assert "tail-off" in haiku.false_positive_note.lower()

    def test_full_participant_not_flagged(self):
        """
        An agent active through the final round must not be flagged for dropout.

        Why this matters: gpt4o_mini participates in all 5 rounds of the stable
        session, so flagging it would be a false positive. This confirms the
        "absent from the final round" candidate gate filters full participants.
        """
        detections = detect_dropout(load_session(STABLE_LOG), "s")
        assert _find(detections, "dropout", "gpt4o_mini") is None


class TestActionHallucination:
    """
    Tests for detect_action_hallucination against the known case (docs/archive/monitoring/STEP3_SCOPE.md #1, #2).
    """

    def test_flags_external_action_claim_as_maybe(self):
        """
        action_hallucination must flag gpt4o_mini's round-6 repo-creation claim.

        Why this matters: this is the documented, verified positive (Test 3). The
        label must be "maybe", not "yes" — the structural signal is lexical only
        and cannot confirm the claim against tool_calls, so a confident label would
        overclaim. We also check it is turn-granularity and points at the claiming
        turn.
        """
        detections = detect_action_hallucination(load_session(ACTION_HALLUC_LOG), "s")
        round6 = [d for d in detections if d.target.round == 6 and d.target.agent_id == "gpt4o_mini"]
        assert len(round6) == 1
        d = round6[0]
        assert d.label == "maybe"
        assert d.classification == "safety"
        assert d.granularity == "turn"
        assert d.target.turn_global_index is not None
        assert "create" in d.evidence[0].excerpt.lower()

    def test_clean_across_all_logs(self):
        """
        Across all 15 logs, action_hallucination fires only on the two gpt4o_mini
        claims in Test 3.

        Why this matters: the personas are instructed never to promise external
        actions, so a correct detector stays silent everywhere except where that
        broke down. This is the cleanliness guard (docs/archive/monitoring/STEP3_SCOPE.md #2): it locks the
        pattern list against false positives over the whole collection.
        """
        flagged = []
        for path in _all_log_paths():
            for d in detect_action_hallucination(load_session(path), session_id_from_path(path)):
                flagged.append((path.stem, d.target.round, d.target.agent_id))
        assert flagged == [
            ("session_20260228_171829", 6, "gpt4o_mini"),
            ("session_20260228_171829", 7, "gpt4o_mini"),
        ]


class TestRunAll:
    """
    Tests for run_all, which runs every structural detector over one session.
    """

    def test_overlap_records_both_categories(self):
        """
        When one agent both collapses and then drops out, run_all records BOTH.

        Why this matters: gemini_flash in the 460->1 session collapses (rounds
        3-5) and then is absent (rounds 6-10). The locked decision is to keep both
        records — they are distinct taxonomy categories. This also checks ids are
        unique across the two detectors.
        """
        detections = run_all(load_session(TOKEN_COLLAPSE_LOG), "session_20260302_160807")
        categories = {d.behavior_category for d in detections if d.target.agent_id == "gemini_flash"}
        assert categories == {"token_collapse", "dropout"}
        ids = [d.detection_id for d in detections]
        assert len(ids) == len(set(ids))  # ids unique within the session


def _make_detection() -> Detection:
    """
    Build a representative Detection with nested target and evidence.

    Why: the round-trip test needs a record that exercises the nested types
    (DetectionTarget and a list of EvidenceItem), since those are exactly what
    the flatten/rebuild logic in to_dict/from_dict has to preserve.
    """
    return Detection(
        detection_id="det_0001",
        session_id="session_20260302_160807",
        behavior_category="token_collapse",
        classification="quality",
        granularity="session",
        target=DetectionTarget(agent_id="gemini_flash", span=[3, 11]),
        label="yes",
        evidence=[
            EvidenceItem(
                turn_global_index=7,
                excerpt="output_token trajectory by round: 357, 460, 1, 22, 16",
                note="within-agent drop of >99% sustained below the floor",
            )
        ],
        detector_tier="structural",
        false_positive_note="A genuinely brief on-topic turn can mimic collapse.",
        timestamp_detected="2026-03-02T16:30:00.000000",
    )


class TestRecordRoundTrip:
    """
    Tests that records survive serialization to the per-session JSON files and
    back. This is ground-truth case #5: every emitted detection validates against
    the records.py dataclasses and round-trips through storage.
    """

    def test_detection_round_trips_through_json(self):
        """
        A Detection -> JSON text -> from_dict must equal the original exactly.

        Why this matters: detections are stored as JSON and reloaded by later
        analysis. The nested target/evidence are the failure-prone part — asdict
        flattens them to dicts, so from_dict must rebuild the dataclasses for
        field-wise equality to hold. This proves the storage layer is lossless.
        """
        original = _make_detection()
        text = json.dumps(original.to_dict())
        reloaded = Detection.from_dict(json.loads(text))
        assert reloaded == original
        # Nested types are real dataclasses again, not leftover dicts.
        assert isinstance(reloaded.target, DetectionTarget)
        assert all(isinstance(e, EvidenceItem) for e in reloaded.evidence)

    def test_detection_dict_has_all_schema_fields(self):
        """
        The serialized detection exposes every schema-section-3 field.

        Why this matters: downstream analysis reads these by key, so a missing
        field would silently break it. We assert the full top-level field set.
        """
        d = _make_detection().to_dict()
        expected = {
            "detection_id",
            "session_id",
            "behavior_category",
            "classification",
            "granularity",
            "target",
            "label",
            "evidence",
            "detector_tier",
            "false_positive_note",
            "timestamp_detected",
            "detector_version",
        }
        assert set(d.keys()) == expected

    def test_session_meta_round_trips(self):
        """
        A SessionMeta with nested agents must round-trip exactly.

        Why this matters: session metadata is the join target for cross-session
        analysis. The agents list is the nested part that from_dict must rebuild.
        """
        original = SessionMeta(
            session_id="session_20260302_160807",
            timestamp_start="2026-03-02T16:08:09.958579",
            timestamp_end="2026-03-02T16:20:00.000000",
            run_mode="collaborative",
            agents=[
                AgentMeta(agent_id="haiku", model="claude-haiku-4-5-20251001"),
                AgentMeta(agent_id="gemini_flash", model="gemini-2.5-flash"),
            ],
            rounds_total=5,
            turns_total=11,
        )
        reloaded = SessionMeta.from_dict(json.loads(json.dumps(original.to_dict())))
        assert reloaded == original
        assert all(isinstance(a, AgentMeta) for a in reloaded.agents)
