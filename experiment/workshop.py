"""Grade the fixed development workshop schedule without model-based judgments.

Times are integer minutes after midnight. Protocol coverage is checked separately
from schedule correctness so a feasible artifact cannot imply collaboration.
"""

from collections.abc import Mapping


CRITERIA = ("schedule_schema", "final_stage", "durations", "activity_order", "deadline")


def schedule_checks(payload: object) -> dict[str, bool]:
    """Check the declared workshop constraints on one parsed artifact.

    Args:
        payload: Parsed JSON candidate, including possibly invalid structures.
    Returns:
        Separate Boolean results for schema, stage, durations, order, and deadline.
    Why:
        Fixed integer constraints provide an independent, provider-free oracle.
    """
    activities = payload.get("activities") if isinstance(payload, Mapping) else None
    valid = (
        isinstance(payload, Mapping) and set(payload) == {"stage", "activities"}
        and payload["stage"] in ("provisional", "final")
        and isinstance(activities, Mapping)
        and set(activities) == {"welcome", "practical", "cleanup"}
        and all(isinstance(v, (list, tuple)) and len(v) == 2
                and all(type(t) is int and 0 <= t < 1440 for t in v)
                and v[0] < v[1] for v in activities.values())
    )
    result = dict.fromkeys(CRITERIA, False)
    result["schedule_schema"] = bool(valid)
    if valid:
        welcome, practical, cleanup = (activities[k] for k in ("welcome", "practical", "cleanup"))
        result.update(
            final_stage=payload["stage"] == "final",
            durations=welcome == [540, 555] or welcome == (540, 555),
            activity_order=welcome[1] <= practical[0] and practical[1] <= cleanup[0],
            deadline=cleanup[1] <= 600,
        )
        result["durations"] &= practical[1] - practical[0] == 30 and cleanup[1] - cleanup[0] == 15
    return result
