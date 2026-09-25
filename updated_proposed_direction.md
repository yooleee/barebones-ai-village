# Updated proposed direction

## Purpose and status

Build an environment in which models can develop their own ways of collaborating and managing external memory. Study what behavior develops, whether it remains consistent, and whether it improves outcomes.

This proposal is for the project owner to review and guide subsequent architecture work. The sequence below is accepted as the proposed direction. Detailed implementation choices remain open. Documentation and other Phase 5C changes will be reviewed for cleanup before implementation begins.

The direction changes who controls participation, memory, and working practices. It goes beyond comparing memory configurations or adding a single-model baseline.

## Research questions

1. **Collaboration:** How do independently operating models choose to communicate, coordinate, wait, disagree, and finish work? When does this help compared with a single model?
2. **Memory:** How do models choose what to retain, retrieve, revise, or discard, and how do those choices affect later behavior and results?
3. **Behavioral continuity:** Do model-authored memories and working principles produce recognizable, persistent approaches across tasks? When are those approaches useful, limiting, or unstable?

Task quality and resource use remain necessary measurements. They evaluate the consequences of these behaviors rather than define the entire research focus.

## Independent participation

Remove the requirement that every participant speak once, in a fixed order, during each round.

Each participant would have an independent execution loop. It could inspect available information, work, communicate, use memory, or explicitly wait. One participant could continue working while another waits for a response.

For example, one model could identify an ambiguity and ask a question. Another could investigate an unrelated part of the task while a third responds. The first model would resume when the requested information arrived, without waiting for a complete round.

Scheduling machinery remains necessary because models operate through discrete API calls. The scheduler should execute participant decisions instead of prescribing a conversational sequence.

The following choices require explicit treatment:

- Whether messages go to everyone, named recipients, or both.
- What information a participant sees when it resumes.
- How it learns that shared information changed while it was working.
- How waiting differs from being finished or becoming unavailable.
- How the system stops when participants disagree about completion.

These are consequential research conditions. Simultaneous activity introduces stale information, duplicated work, and conflicting updates. Those may also become meaningful collaboration phenomena. The environment should record them rather than silently force agreement.

## Participant-operated memory

Participants should control the memory lifecycle instead of relying primarily on compulsory session summaries and automatically supplied recent records.

A participant should be able to decide:

- Something is worth retaining.
- A previous experience may be relevant and should be retrieved.
- A stored belief or procedure needs revision.
- A record is no longer useful and should be discarded or archived.
- An experience should remain personal or be shared.

These choices need not be expressed through a mandatory session-summary template. Memory content could be free-form, with lightweight metadata maintained by the environment for ownership, provenance, and revision history.

This preserves flexibility while allowing observation of what a participant wrote, what it later accessed, and what changed. Removing an active memory could leave an inaccessible audit record for research purposes. That record must not quietly remain available to the participant.

The environment provides capabilities and boundaries. It does not decide which lessons the participant ought to learn.

## Model-authored working principles

A participant-maintained working-principles file would contain its own preferences, principles, or procedures, developed and revised through experience. It would serve a role analogous to a personal agent instruction file, with content authored by the participant rather than the user.

For example, a participant might decide:

> Before accepting a shared conclusion, check whether it resolves the disagreement that produced it.

Another might develop a preference for producing a concrete draft early and revising it through discussion. These examples illustrate possible behavior, not instructions to impose on participants.

The research interest is whether participants develop such practices themselves, follow them later, and revise them when they prove unhelpful.

| Component | Purpose |
|---|---|
| Experience memory | Records events, observations, outcomes, and unresolved issues. |
| Working principles | Stores participant-authored guidance intended to influence future behavior. |
| Environment rules | Defines capabilities, access permissions, resource limits, and operational boundaries. |

A working-principles file remains external context. It does not change model weights, and its existence does not establish a stable personality. Consistency must be observed across subsequent behavior.

A model-authored rule can become as restrictive as a user-authored rule. Participants should be able to question, revise, and remove their own principles. The environment should not require every model to maintain a particular number of rules or produce a reflection after every task.

Strongly prescribed starting personalities would complicate interpretation of characteristics developing through experience. A minimal initial role is a reasonable starting proposal, while acknowledging that pretrained tendencies remain.

## Minimal behavioral constraints and reliable observation

Exact response formats, compulsory speaking opportunities, prescribed roles, and forced consensus can influence the collaboration being studied.

| Kind of structure | Proposed treatment |
|---|---|
| Behavioral prescriptions | Reduce fixed turn order, mandatory conversational formats, compulsory summaries, and prescribed collaboration roles. |
| Operational boundaries | Retain access controls, bounded spending, a stop mechanism, and reliable state handling. |
| Research records | Retain task identity, configuration, model versions, memory lineage, messages, actions, and resource accounting. |

Structured recording does not require structured conversation. Participants can communicate naturally while the environment records who acted, what they could access, and what happened.

Memory actions need a reliable interface, but memory content does not need a rigid conceptual template. A small action vocabulary can support reliable execution without prescribing the reasoning or prose behind its use.

Some constraints inevitably influence behavior. The aim is to make them minimal, explicit, and inspectable, rather than assume that removing all structure produces a neutral environment.

## Project owner as task setter and observer

The project owner provides tasks and operates the project. Participants control their approaches, communication, memory content, and working principles.

This means avoiding manual memory editing, coaching during sessions, and selectively correcting participant-authored rules during a study. Any intervention that occurs should be recorded.

Choosing tasks, models, tools, initial instructions, and resource limits still influences the environment. Direct user participation in memory and problem-solving can be removed, but the system cannot be independent of its initial design. Research should distinguish initial conditions from ongoing intervention.

## Accepted sequence

1. **Define the participant autonomy boundary.** Specify what each model can observe and choose, including communication, waiting, memory operations, and working-principle revision. Explicitly identify existing behavioral constraints to remove.
2. **Build the smallest environment supporting those choices.** Introduce independent execution and participant-operated memory incrementally, retaining evidence and ownership guarantees.
3. **Verify behavior offline.** Check that participants can act without a compulsory sequence, wait and resume correctly, control their own memory, and remain within declared permissions and budgets.
4. **Observe initial behavior under bounded tasks.** Establish whether participants exercise the new capabilities. Do not require them to exhibit a particular personality or memory strategy.
5. **Then compare conditions.** Use single-model controls and selected memory or coordination comparisons to investigate which capabilities account for useful differences.

The next architectural objective is a minimal combination of independent participation and participant-controlled memory. It does not require implementing every possible advanced-memory feature.

Phase 5C documentation and other changes will be reviewed for cleanup before this implementation sequence begins.
