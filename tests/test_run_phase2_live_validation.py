"""Tests for the bounded Phase 2 live-validation protocol."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_phase2_live_validation import (
    PROJECT_ROOT,
    POEM_PROMPT,
    SMOKE_PROMPT,
    ValidationStop,
    _configure_run,
    _validate_memory_boundary,
    build_run_specs,
    hash_tree,
)
from village.config import load_config


def test_protocol_has_exact_prompts_order_and_run_count():
    """The paid plan should match the approved 3 + 3 + 9 protocol."""
    specs = build_run_specs()

    assert len(specs) == 15
    assert [spec.stage for spec in specs[:3]] == ["smoke"] * 3
    assert [spec.prompt for spec in specs[:3]] == [SMOKE_PROMPT] * 3
    assert [spec.stage for spec in specs[3:6]] == ["independent_poem"] * 3
    assert [spec.prompt for spec in specs[3:]] == [POEM_PROMPT] * 12
    assert [spec.expected_prior_count for spec in specs[6:]] == [
        0,
        1,
        2,
        0,
        1,
        2,
        0,
        1,
        2,
    ]


def test_protocol_isolates_independent_runs_and_shares_only_within_sequence():
    """Memory paths should prevent contamination across replications."""
    specs = build_run_specs()

    independent_groups = [spec.memory_group for spec in specs[:6]]
    assert len(independent_groups) == len(set(independent_groups))
    for offset, sequence in zip((6, 9, 12), ("A", "B", "C"), strict=True):
        groups = {spec.memory_group for spec in specs[offset : offset + 3]}
        assert groups == {f"cumulative_poem/sequence_{sequence}"}


def test_memory_boundary_preserves_absent_and_partial_shared_memory():
    """Personal counts are exact while shared counts may lag validly."""
    counts = {
        "personal": {"haiku": 2, "gpt4o_mini": 2, "gemini_flash": 2},
        "shared": 1,
    }

    _validate_memory_boundary(counts, 2, boundary="test")

    counts["personal"]["haiku"] = 1
    with pytest.raises(ValidationStop, match="Unexpected personal memory"):
        _validate_memory_boundary(counts, 2, boundary="test")


def test_hash_tree_detects_file_content_without_using_absolute_paths(tmp_path):
    """Protected-state hashes should be stable and safe to store in metadata."""
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "memory.json").write_text(
        json.dumps({"session_count": 1}), encoding="utf-8"
    )

    first = hash_tree(tmp_path)
    (nested / "memory.json").write_text(
        json.dumps({"session_count": 2}), encoding="utf-8"
    )
    second = hash_tree(tmp_path)

    assert set(first) == {"nested/memory.json"}
    assert first != second


def test_run_bundles_stay_outside_legacy_log_tree(tmp_path):
    """Phase 2 events should not be mistaken for historical session JSONL."""
    config = load_config(PROJECT_ROOT / "config.yaml")
    spec = build_run_specs()[0]
    output_root = tmp_path / "study-one"

    _configure_run(
        config,
        spec,
        output_root=output_root,
        experiment_id="test-study",
    )

    assert Path(config.experiment.run_root) == (
        PROJECT_ROOT / "data" / "runs" / "validation" / "study-one"
    )
