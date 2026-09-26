# Structural monitoring reference

The offline monitor flags narrow patterns in recorded conversation. It does not grade
collaboration, task success or memory effectiveness. Earlier monitoring plans are historical,
not the project's next implementation sequence.

## Components and records

`monitor/loader.py` reads JSONL without changing it. `turn_global_index` counts every
entry in file order, starting at one, including user entries. Round and turn numbers
cannot substitute for this index because participation can have gaps.

`monitor/detectors/structural.py` produces findings. `monitor/run_offline.py` writes
separate files under `monitor_output/detections/` and `monitor_output/sessions_meta/`,
keyed by session ID. Detector records carry evidence, labels and qualifications. Unsupported legacy conditions remain unknown/null, including run mode, task, gradeability
and completion. The batch driver also reads modern bundles through `experiment.legacy`.
Authoritative run evidence belongs to `experiment/`, not the monitor.

## Implemented detectors

| Detector | Rule | Interpretation |
| --- | --- | --- |
| Token collapse | After at least two prior active rounds, output is below 30 tokens and below 10% of the participant's prior running median. | Detects an abrupt relative reduction. It does not identify a provider defect or prove poor task performance. |
| Dropout | A participant is absent at the session's final round. Last activity within the first quarter of rounds receives `yes`, later departure `maybe`. | A trailing absence signal. Legacy logs cannot distinguish error silencing, budget exhaustion and natural stopping. There is no minimum substantive-participation threshold. |
| Action hallucination | Lexical patterns flag first-person claims of external actions. | A `maybe` signal. Matching language is not proof that an action was impossible or falsely claimed. |

## Calibration limits

The original structural calibration used 15 legacy logs. In
`logs/phase_1/session_20260302_160807.jsonl`, Gemini output tokens were
357, 460, 1, 22 and 16 before its later absence. This anchors collapse detection.
In `session_20260228_171829.jsonl`, Gemini spoke in only the first of eight rounds.
The contemporary testing narrative attributes this to errors, but that cause is not
recoverable from the turn log alone. Later departures in `session_20260228_165323.jsonl`
were described as convergence and remain qualified dropout findings.

The action detector found two Mini claims in `session_20260228_171829.jsonl` during
calibration. A later Phase 2 run produced a lexical false positive about building on
collaborators' ideas. Use findings as inspection aids, not reliable semantic judgments.
A proposed structural looping detector failed calibration and was deferred. Role-drift
and model-judgment plans were not implemented by these milestones.

`tests/test_detectors_structural.py` retains the real-log examples and synthetic boundary
checks. Original calibration discussion and superseded monitoring designs are recoverable
from private checkpoint `5e17f5a` on `pre-audit` at their original paths under this directory.

Older detector output cites “STEP2_SCOPE.md 4.6”. That historical section is summarized
in the dropout row above. Its output wording is retained for compatibility.
