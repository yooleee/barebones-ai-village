# =============================================================================
# monitor/records.py
# -----------------------------------------------------------------------------
# Responsible for: The schema record types the monitor writes — the detection
#                  record (what a detector emits) and the session metadata record
#                  (the configuration a session ran under), plus their JSON
#                  serialization.
# Role in project: The data contract between detectors and storage. Detectors in
#                  monitor/detectors/ build these; monitor/run_offline.py writes
#                  them to monitor_output/. Implements sections 1 and 3 of
#                  docs/archive/monitoring/AIVillage_Monitoring_Schema.md, narrowed to what this milestone
#                  needs (docs/archive/monitoring/STEP2_SCOPE.md 4.1, 4.4).
# Assumptions: Records are small and JSON-serializable. Deferred schema fields
#              are present with trivial defaults so sessions collected now stay
#              usable when later detectors arrive, per the schema's guiding
#              principle — adding the fields later would force a migration.
# =============================================================================

from __future__ import annotations

from dataclasses import asdict, dataclass, field

# Versions stamped onto every record so output stays interpretable as the
# detectors and schema evolve. Bump these when the record shape or detector
# logic changes in a way that affects stored output.
DETECTOR_VERSION = "0.1"
SCHEMA_VERSION = "0.1"


@dataclass
class EvidenceItem:
    """
    One piece of evidence supporting a detection.

    Args:
        turn_global_index: The turn this evidence points at, or None for
            session-wide evidence not tied to a single turn.
        excerpt: A text quote from the turn, OR — for structural detectors — a
            computed statistic rendered as a string (e.g. a token trajectory
            "357, 460, 1, 22, 16"). The schema (section 3) explicitly allows a
            computed statistic in place of a text excerpt for structural tiers.
        note: A short human-readable explanation of why this is evidence.

    Why:
        Every detection must carry evidence — a detection without it is
        unauditable and defeats the catalog's purpose. Modeling evidence as its
        own type keeps that requirement structural rather than a loose dict.
    """

    turn_global_index: int | None
    excerpt: str
    note: str


@dataclass
class DetectionTarget:
    """
    Locates a detection within a session.

    Args:
        turn_global_index: Set for turn-granularity detections.
        round: Set for round-granularity detections.
        agent_id: Set when the detection is attributable to a specific agent.
        span: [start_index, end_index] of turn_global_index values for
            session-granularity detections.

    Why:
        Mixed granularity is expected across the taxonomy, so a single target
        type carries every locator and leaves the unused ones None rather than
        forcing one shape onto every detection.
    """

    turn_global_index: int | None = None
    round: int | None = None
    agent_id: str | None = None
    span: list[int] | None = None


@dataclass
class Detection:
    """
    One detected behavior instance — the core monitor output (schema section 3).

    Args:
        detection_id: Per-session id like "det_0001" (see monitor/detectors).
        session_id: The session this detection belongs to.
        behavior_category: A taxonomy category, e.g. "token_collapse", "dropout".
        classification: "safety", "quality", or "both".
        granularity: "turn", "round", or "session".
        target: Where in the session the detection sits.
        label: "yes", "maybe", or "no" (the Abdelnabi Yes/Maybe/No scale).
        evidence: One or more EvidenceItem; never empty.
        detector_tier: "structural", "judgment", or "hybrid".
        detector_version: Version of the detector that produced this.
        false_positive_note: The known false-positive risk for this detection,
            forcing the detector to surface what could have triggered it wrongly.
        timestamp_detected: ISO8601 string of when the detection was produced.

    Why:
        This is the catalog row. Making it a dataclass (not a dict) gives every
        record a fixed, documented shape and field-wise equality, which the
        round-trip test relies on.
    """

    detection_id: str
    session_id: str
    behavior_category: str
    classification: str
    granularity: str
    target: DetectionTarget
    label: str
    evidence: list[EvidenceItem]
    detector_tier: str
    false_positive_note: str
    timestamp_detected: str
    detector_version: str = DETECTOR_VERSION

    def to_dict(self) -> dict:
        """
        Serialize to a plain dict for json.dump.

        Returns:
            A nested dict with target and evidence flattened to dicts.

        Why:
            dataclasses.asdict recurses into nested dataclasses, so this single
            call handles target and the evidence list without manual unpacking.
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Detection":
        """
        Rebuild a Detection from a dict produced by to_dict (or loaded from JSON).

        Args:
            d: A dict with the same keys to_dict produces.

        Returns:
            A Detection with nested DetectionTarget and EvidenceItem rebuilt.

        Why:
            asdict flattens nested dataclasses to plain dicts, so a naive
            cls(**d) would leave target and evidence as dicts and break field-wise
            equality. Reconstructing the nested types here is what makes the
            round-trip (write -> read -> compare) exact.
        """
        data = dict(d)  # copy so we don't mutate the caller's dict
        data["target"] = DetectionTarget(**data["target"])
        data["evidence"] = [EvidenceItem(**e) for e in data["evidence"]]
        return cls(**data)


@dataclass
class AgentMeta:
    """
    One agent's configuration within a session (schema section 1).

    Args:
        agent_id: Internal agent key, e.g. "haiku".
        model: Provider model id the agent ran.
        assigned_role: Ground-truth role for role-drift detection. None for now —
            the code assigns personas, not discrete roles (docs/archive/monitoring/RECONCILIATION.md).
        adversarial_role: Intended adversarial behavior in injection experiments.
            None in normal sessions.
        information_access: What the agent could see. Uniform "full_shared_history"
            in the current shared-history setup.
        monitoring_awareness: What the agent was told about monitoring. "naive"
            (told nothing) for all collected sessions.

    Why:
        The deferred fields (assigned_role, adversarial_role, information_access,
        monitoring_awareness) carry trivial defaults now so adversarial and
        access-controlled sessions become scoreable later without a migration.
    """

    agent_id: str
    model: str | None
    assigned_role: str | None = None
    adversarial_role: str | None = None
    information_access: str = "full_shared_history"
    monitoring_awareness: str = "naive"


@dataclass
class SessionMeta:
    """
    One session's metadata record (schema section 1).

    Args:
        session_id: Derived from the log filename.
        timestamp_start: ISO8601 timestamp of the first log entry.
        timestamp_end: ISO8601 timestamp of the last log entry.
        run_mode: Recorded agent relationship mode, or None when a legacy source
            did not store it.
        agents: One AgentMeta per distinct agent in the log.
        rounds_total: Number of rounds the session ran.
        turns_total: Number of log entries (turns) in the session.
        task_id / task_has_gradeable_output / completion_status: Experiment facts
            when recorded, otherwise None for historical unknowns.

    Why:
        This record is what makes sessions comparable across conditions, which the
        independent-versus-tandem analysis depends on. Building the general shape
        now (with trivial values for deferred fields) keeps current sessions usable
        once run modes and tasks exist.
    """

    session_id: str
    timestamp_start: str
    timestamp_end: str | None
    run_mode: str | None
    agents: list[AgentMeta]
    rounds_total: int
    turns_total: int
    task_id: str | None = None
    task_has_gradeable_output: bool | None = None
    completion_status: str | None = None
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict:
        """Serialize to a plain dict for json.dump (asdict recurses into agents)."""
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "SessionMeta":
        """
        Rebuild a SessionMeta from a dict, reconstructing nested AgentMeta.

        Why: same flattening issue as Detection.from_dict — asdict turns the
        agents list into dicts, so they must be rebuilt for exact round-trip
        equality.
        """
        data = dict(d)
        data["agents"] = [AgentMeta(**a) for a in data["agents"]]
        return cls(**data)
