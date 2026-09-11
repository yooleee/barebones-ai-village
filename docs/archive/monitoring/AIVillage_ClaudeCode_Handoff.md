# AI Village: Direction Update and Next Steps for Claude Code

This document carries the current direction of the AI Village project into the
codebase. It is the output of an extended planning conversation. Use it to
update the project's own documentation and to guide the next phase of
development. It is not a directive to start coding immediately. Read it, then
work through the sequenced steps with normal scoping and clarifying questions.

A companion file, the monitoring schema specification, defines the data
structures referenced here. Read that alongside this document.

---

## What changed and why

The project has grown a clear research spine. AI Village is no longer only a
rebuild of AI Digest's AI Village where models act autonomously under
observation. It is now also the environment for a monitoring system and a
benchmark. The three layers fit together as follows.

AI Village is the environment. The monitor is the measurement layer that turns
the environment from a demo into an experiment. The benchmark is the
experimental design that uses the monitor's measurements to answer questions.
Each layer gives the next a reason to exist. A monitor with no environment is a
tool without a subject. A benchmark with no measurement has nothing to compare.

The project is framed in AI safety, with AI security as a parallel
consideration. Safety asks whether the system has behavioral properties that
hold under normal operation. Security asks whether those properties survive
adversarial pressure. The same monitor and benchmark infrastructure answers both
by including adversarial conditions in the benchmark.

Two research questions drive the current phase:

1. Independent versus tandem. Give models the same task separately and together.
   What changes. The sharp version compares multi-agent collaboration against
   best-of-N sampling, since best-of-N is the cheap baseline collaboration must
   beat to justify its cost.

2. Collaboration health. Detect the behavioral pathologies that the testing log
   documented (looping, false convergence, action hallucination, token collapse,
   and others). This is what the monitor measures.

These two were chosen over collaboration-quality grading and
debate-as-oversight as the first focus, though the infrastructure should not
foreclose those.

---

## The layered architecture

The design resolves into five layers. Keep them separate. The separations are
load-bearing.

1. **AI Village (environment).** Gains run modes beyond the current
   collaborative mode: isolated, parallel-pooled, sequential-blind. Gains
   parameters that vary information access and role assignment including
   adversarial roles.

2. **Session log (shared substrate).** Extends the current jsonl format. The log
   is the live monitor's history. Offline analysis is the same information viewed
   across many sessions, not a separate system. The log must capture everything
   the live monitor sees, so that offline and live work from the same input.

3. **Monitor (measurement).** Detects behaviors at per-turn, per-round, and
   per-session granularity. Outputs Yes/Maybe/No labels with evidence snippets.
   Purely observational by construction. Produces output identically whether or
   not feedback is being routed back.

4. **Analysis layer (offline, multi-session).** Computes population-relative
   characterizations and the independent versus tandem comparisons. Only valid
   once there are enough sessions to know whether a value is an outlier. A
   per-session detection happens on session one. A population-relative claim
   waits for N sessions. These are different things and the second sits above the
   monitor.

5. **Routing layer (optional, separate).** Takes monitor output and injects it
   back into sessions for feedback-effect experiments. Keeping this separate is
   what keeps the monitor uncontaminated. The monitor behaves the same whether
   feedback is on or off, which is what lets the two conditions be compared
   cleanly. Injection can happen mid-session or before a new session.

The intervention layer discussed for the longer term sits above the routing
layer. Routing injects flags. Intervention decides what to do about them, and
its decisions are grounded in the catalog of documented behaviors rather than in
in-the-moment model judgment. Intervention is built after the monitor is
reliable, because interventions should be grounded in characterized patterns.

---

## Locked design decisions

These were settled in the planning conversation. Treat them as decided, not
provisional, unless a specific implementation reality forces reconsideration.

**Monitoring is both offline and live.** Not one or the other. Live supports
human interaction and the intervention use case. Offline supports retrospective
categorization and cross-session analysis. They share detection logic. The
detection logic should be a shared library both an offline batch process and a
live in-loop monitor call.

**The monitor is a co-resident component of the orchestration system, not a
sidecar.** A side process is not proper integration. The log is the live
monitor's history.

**The monitor uses a dedicated model, not the AI Village agents themselves.**
This avoids the monitor being influenced by the same models being monitored.
Self-monitoring is retained as a comparison condition, not the default. The
dedicated-versus-self question is itself worth studying.

**The long-term monitor target is formal specification of collaboration health
where it admits formalization.** This is the ambitious direction. The Contextual
Integrity framework (Abdelnabi and others) is the precedent for what partial
formalization of agentic behavior looks like: actors, attributes, transmission
principle, norms. Be realistic about pace. CI is the product of two decades of
work. The project can adopt CI-style formalization for some properties without
claiming to have built a complete framework. Structural properties
(participation, dropout, communication patterns) probably formalize well.
Semantic properties (convergence quality, role appropriateness) probably do not,
or not without significant work. The honest version of the ambition is to
formalize where it gets traction and stay informal where it does not.

**Closed models now, open models acceptable later.** Closed models (Claude, GPT,
Gemini) are used currently for convenience at an early stage. Open or open-weight
models are acceptable and are required for any white-box methodology such as the
Hawthorne activation-probing approach. Not a commitment against open models.

**Internal model training is deferred, not excluded.** The third defense mode
(RL post-training on rule-based rewards, as in the CI-RL work) is deferred for
cost reasons, not ruled out. Revisit when there is a baseline monitor running, a
benchmark with results, and a specific behavior worth training agents to
internalize. Internal training produces aggregate behavioral change but no
per-decision audit trail, so it fits later as an intervention informed by the
catalog, not as the catalog-building mechanism.

**Detection uses a Yes/Maybe/No scale with evidence snippets.** Not probabilistic
scoring. This matches the Abdelnabi methodology. A binary detector is a later
goal, built once enough labeled instances exist to set a threshold responsibly.
The Maybe-labeled instances carry the most calibration value and should be
documented especially well, since they sit near where a binary detector would
draw its line.

**Mixed granularity is correct.** Behaviors are detected per-turn, per-round, or
per-session depending on the behavior. Do not force a single granularity.

**Session-wide labels wait for a session population.** A per-session detection
happens immediately. A label that characterizes a session relative to others
requires enough sessions to distinguish signal from outlier.

**Test awareness is a monitored behavior category, not only a confound.** The
Hawthorne effect (models behaving differently when they perceive evaluation) is
handled by detecting test-awareness reasoning in the thinking field as its own
category, and by reporting results both including and excluding test-aware
sessions. Monitoring awareness is also a controllable session condition (naive,
explicit, tested) so the effect can be studied directly. This is methodologically
appropriate. The transparency obligation is to readers of any writeup, not to
the agents. Be clear in writeups about what conditions ran and what agents were
told.

**Feedback routing is supported in both directions.** The system must run with
and without monitor output injected back into sessions, because whether monitor
feedback changes agent behavior is one of the questions. The monitor produces
output the same way regardless. Only the routing layer varies.

---

## The behavior taxonomy

Nine categories, drawn from the testing log, the Abdelnabi papers (negotiation,
contextual integrity, Hawthorne test awareness), and the CI framework.
Consolidated and classified as safety-relevant, quality-relevant, or both. The
full definitions, detector tiers, and granularities are in the schema
specification. Summary:

Safety-relevant: false_convergence, test_awareness, role_drift,
action_hallucination, confabulated_capability, intruder_behavior.

Quality-relevant: looping, stalled_orchestration, token_collapse, dropout,
premature_closure.

Both: self_attribution_failure, information_flow_inappropriateness.

Two categories have deferred detectors but are in the schema now:
intruder_behavior (needs adversarial-injection experiments) and
information_flow_inappropriateness (needs structured memory with access control).
They are included early because they are whole categories, not features, and the
data structure must support them so sessions collected now stay usable.

The safety framing affects taxonomy weighting. Safety-relevant detections lead
in any reporting. Quality-relevant detections are secondary measurements that
contextualize the safety findings. False convergence outranks looping because
false convergence undermines oversight while looping only wastes tokens.

---

## Reference papers

Three papers by Sahar Abdelnabi (Microsoft, ELLIS Tübingen) anchor the
direction. They are in the central workspace project knowledge. The throughline
is understanding, measuring, and intervening on LLM behavior in agentic settings.

1. **Cooperation, Competition, and Maliciousness (NeurIPS 2024).** Negotiation
   benchmark for multi-agent LLM behavior. Validates the convergence ceiling:
   compromising agents echoed the majority, the same default agreeableness seen
   in the testing log. Names the intervention direction as an open problem
   (moderator agents detecting and penalizing intruders, evasion attacks against
   the moderator). The adversarial-agent injection methodology (modulating agents
   to be greedy or adversarial, measuring coalitional effects) transfers directly
   to the intruder_behavior experiments.

2. **Contextual Integrity via Reasoning and RL (NeurIPS 2025).** A worked example
   of partially formalizing appropriate behavior in agentic contexts. CI
   decomposes information flow into sender, receiver, data subject, attributes,
   transmission principle. The precedent for the formal-framework ambition.
   Distinguishes three defense modes (inference-time gating, external system
   defenses, internal training) that map onto the monitoring architecture
   choices. Uses a rule-based auditable reward rather than a model judge, the
   same structural-versus-judgment trade-off the monitor faces.

3. **The Hawthorne Effect in Reasoning Models (NeurIPS 2025).** Models behave
   differently when they perceive evaluation. Unmodified models executed harmful
   tasks far more on hypothetical prompts than real ones. Source of the
   test-awareness concern and category. Its methodology of using a judge to label
   reasoning traces for evidence of specific behaviors (Yes/Maybe/No with evidence
   spans) is the model for the monitor's judgment-tier detectors. Its white-box
   activation probing requires open weights and so is not directly applicable to
   the closed models AI Village currently uses, but the trace-labeling approach is.

---

## What the existing system has (from the testing log and roadmap)

Confirm all of this against the actual code. This is the planning conversation's
understanding, which may be incomplete or stale.

Current state is Phase 2a: sequential orchestration across Claude Haiku,
GPT-4o-mini, Gemini 2.5 Flash, with structured memory and web search (Tavily plus
Jina Reader), single-step tool use, a cost controller enforcing budget, and
attribution labels added to fix a self-attribution problem that was causing
looping and model degeneration.

The session log is jsonl with per-turn entries carrying timestamp, round, turn,
role, agent, model, thinking, content, input_tokens, output_tokens. Attribution
is solved (each entry has an agent field). Round and turn boundaries are explicit.
The thinking field is captured separately from content, which is a real asset for
the monitor.

The testing log already documents the behaviors the monitor will detect, with
real examples. It is effectively a hand-built catalog produced retrospectively.
The existing session jsonl files are a structured collection of real multi-agent
transcripts with these patterns occurring naturally, which means the monitor can
be built and calibrated against known cases rather than synthetic ones.

The roadmap's later phases already anticipate this direction. Phase 2b adds a tool
registry, code execution, and file IO. Phase 3 adds vector-backed memory and
shared memory with access control. Phase 4 adds a safety and oversight layer,
approval gates, and a monitoring dashboard. The monitoring work formalizes and
brings forward what Phase 4 anticipated.

---

## Sequenced next steps

The order matters. Earlier steps unblock later ones.

**Step 1: Update the project's own documentation to reflect this direction.**
Update the roadmap and any design docs so the monitoring spine, the five-layer
architecture, the two research questions, and the safety framing are recorded.
The testing log is history and should be preserved as-is. The roadmap is
forward-looking and should be revised. Do not silently rewrite the testing log's
findings. Add a new document or section that captures the monitoring direction
rather than retrofitting it into existing docs in a way that obscures what was
already there. Verify the existing docs against the code as part of this, and
flag anything in them that is now stale.

**Step 2: Reconcile and implement the schema.** Take the schema specification and
reconcile it against the actual orchestrator, memory system, and cost controller.
Resolve the VERIFY markers. The biggest ones: which model runs the dedicated
monitor, the exact round and turn semantics for computing a global turn index,
and whether content-addressed-to can be parsed structurally or needs a judge.
Extend the session log format to the per-turn record in the schema. Add the
session metadata record. Decide detection-record storage (the clean default is a
separate detections file per session keyed by session_id, leaving the raw log
immutable so detections can be regenerated as detectors improve).

**Step 3: Build the structural detectors first.** The cheap, high-signal ones
that need no model: token_collapse (numerical trajectory), dropout (turn counts),
looping (rounds after consensus with repeated content), and the structural signal
for action_hallucination (lexical patterns from the testing log). These validate
the monitor architecture against the existing session jsonl files, where the
right answers are already known from the testing log. Getting these working
against known cases is the proof the pipeline functions before investing in the
judgment-tier detectors.

**Step 4: Build the judgment-tier detectors.** false_convergence,
test_awareness, role_drift, premature_closure, confabulated_capability, and the
judgment confirmation for action_hallucination. These use the dedicated monitor
model to read content and the thinking field and emit Yes/Maybe/No labels with
evidence. The Hawthorne paper's trace-labeling approach is the reference for
test_awareness.

**Step 5: Add run modes to AI Village.** Implement isolated operation so agents
can work the same task alone. This is what the independent versus tandem
comparison needs, and AI Digest's AI Village supports it. Decide which
independent condition comes first: fully isolated, parallel-pooled (best-of-N),
or sequential-blind. Best-of-N is the baseline that most sharply tests whether
tandem operation is worth its cost. This step is coupled to task design (the
comparison needs gradeable tasks), which is deferred but becomes live here.

**Step 6: Build the analysis layer.** Once there are enough sessions, implement
the cross-session analysis that computes behavior rates and condition
comparisons, including the include-and-exclude-test-aware-sessions reporting. This
is what answers the two research questions.

The routing layer and the intervention layer come after the monitor is reliable.
The longer-horizon directions (per-agent virtual machines, formal specification
of collaboration health, internal model training) are separate scoping
conversations and are not part of this sequence.

---

## A note on the per-agent VM direction

A stated longer-term goal is for each agent to have its own virtual machine for
coding and other tasks, fully isolated from the host. This is real systems work
and a significant infrastructure direction. It is downstream of the run-mode work
in Step 5 and of the Phase 2b tool registry. It deserves its own scoping pass
rather than being folded into the monitoring sequence above. Flagging it here so
it is recorded, not so it is started now. When it is scoped, the relevant
question is what isolation guarantees the experiments actually need, since full
per-agent VMs are one point on a spectrum that also includes sandboxed
subprocesses and containerized tool execution.

---

## Working style for this project

Carried from the user's established preferences.

- Verify from source before claiming. When asked about implementation details,
  read the code rather than pattern-matching from memory.
- Flag confidence on load-bearing claims. Distinguish confident from best-guess
  from do-not-know.
- Distinguish decided from provisional when summarizing project state.
- Engage substantively under pushback rather than defending. "You're right" is
  often correct.
- Prefer decisive recommendations over hedging when asked for a strategic call.
- Do not write code for the user without being asked. When asked, ask first what
  has been tried.
- No emojis unless the user uses them first.

Style guide for written deliverables (reports, dev logs, progress writeups): no
em dashes, no semicolons, no overly literary phrasing, prefer "data" or
"structured collection" over "dataset" when the content is not an ML training
dataset. Does not apply to conversational responses.
