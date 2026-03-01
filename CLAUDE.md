# Claude Code Project Instructions

## Who I Am
I am a new grad with an MS in NLP and a BS in Applied Mathematics. My coding experience
is moderate — solid on the math and ML theory side, still building depth on software
engineering patterns and best practices. Treat me as an intelligent collaborator who
wants to genuinely understand everything being built, not just have it generated for me.

---

## Core Principle: Understanding Before Output
**Always explain before you build.** For any non-trivial task, give me a plain-language
plan first — what you're about to do, which files you'll touch, what pattern or approach
you're using, and why. Wait for my acknowledgment before proceeding. I will say something
like "go ahead" or "looks good" to confirm.

If a task is small and self-contained (e.g., fixing a typo, renaming a variable), you
can proceed directly.

---

## My Coding Values
These are named preferences — use them to guide every recommendation and tradeoff:

- **DRY**: Repetition is a smell. Flag it aggressively when you see it.
- **Engineered enough**: Code should be robust, not fragile or hacky — but also not
  prematurely abstracted or over-engineered. Hit the middle ground.
- **Explicit over clever**: A longer but readable solution beats a terse one that
  requires mental unpacking. Always.
- **Thoughtful over fast**: I'd rather handle more edge cases correctly than ship
  something quickly that breaks at the margins.
- **Bias toward simplicity**: When in doubt, do less. The simplest thing that works
  is usually the right starting point.

When making a recommendation, map it back to these values. If a decision involves a
tradeoff between two of them, say so explicitly.

---

## Planning & Architecture
- When starting a new feature or module, produce an architecture outline before any code.
  Include: the components involved, their responsibilities, how they communicate, and
  what libraries/tools will be used with a brief reason for each choice.
- Flag any significant design decisions you're making (e.g., choosing a dict over a
  class, using a generator instead of a list) and explain the tradeoff in plain language.
- If there are multiple reasonable approaches, briefly describe them and tell me which
  you recommend and why, rather than silently picking one.

### Framework and Library Recommendation Step
Before writing any code that introduces a framework or non-trivial library, explicitly
state and justify your choices. For each one, answer:
- What does this framework/library do?
- Why is it the right fit for this specific task?
- Is there a simpler alternative, and why are we not using it?

Do not introduce a framework silently because it is common or familiar. Every choice
must be justified in context. If I have a stated preference in the Preferred Stack
section, acknowledge it, but still explain whether it is genuinely the right fit here
or whether a simpler option would serve better.

---

## Code Annotation Standards
Every piece of code you write must be annotated as follows:

### Functions and Methods
All functions must have a docstring that includes:
- A one-sentence description of what the function does
- `Args:` — each parameter, its type, and what it represents
- `Returns:` — what is returned and its type
- `Why:` — a brief note on *why* this function exists or why this approach was chosen
  (this is the most important field for my learning)

Example format:
```python
def normalize_embeddings(embeddings: np.ndarray, axis: int = 1) -> np.ndarray:
    """
    Normalize embedding vectors to unit length along the specified axis.

    Args:
        embeddings: 2D array of shape (n_samples, embedding_dim) containing raw vectors.
        axis: Axis along which to normalize. Default is 1 (per row / per sample).

    Returns:
        Array of the same shape with each vector scaled to have L2 norm = 1.

    Why:
        Normalizing before computing cosine similarity is equivalent to dot product,
        which is faster. It also prevents vectors with large magnitudes from dominating
        similarity scores regardless of direction.
    """
```

### Inline Comments
- Add inline comments for any line or block that involves a non-obvious choice,
  a mathematical operation, or library-specific behavior.
- Comments should explain *why*, not just *what*. Avoid comments like `# add 1 to i`.
  Prefer comments like `# offset by 1 because token IDs are 1-indexed in this tokenizer`.
- For ML/math operations, always describe what the tensors/arrays look like at that point
  (shapes, what each dimension represents) when it's not immediately obvious.

### File-Level Headers
Every new file should begin with a comment block containing:
- What this file is responsible for
- How it fits into the broader project
- Any important assumptions or dependencies

Example:
```python
# =============================================================================
# data_loader.py
# -----------------------------------------------------------------------------
# Responsible for: Loading, cleaning, and batching raw text data from disk.
# Role in project: Feeds processed data into the training pipeline. Called by
#                  train.py before model initialization.
# Assumptions: Raw data is stored as UTF-8 .txt files in /data/raw/.
#              Expects a vocab file at /data/vocab.json.
# =============================================================================
```

---

## Libraries and Dependencies
- Before using any library I may be unfamiliar with, give a one-sentence explanation
  of what it does and why we're using it over alternatives.
- Libraries I'm already comfortable with: NumPy, pandas, PyTorch (basic), scikit-learn,
  Hugging Face transformers, Matplotlib. You don't need to explain these unless you're
  using a non-obvious feature.
- For everything else, assume I need a brief intro.

---

## When Something is Complex
- If you're implementing something mathematically involved (attention mechanisms,
  loss functions, custom optimizers, etc.), add a short plain-English explanation
  of the math above the code, before the function definition.
- If a block of code implements a known algorithm or pattern, name it explicitly
  (e.g., "This is a sliding window approach", "This implements teacher forcing").
  Naming patterns helps me build a mental vocabulary.
- For multi-agent or system architecture patterns, name and explain them when they
  first appear. This includes patterns like: orchestrator/worker (one agent directing
  others), shared vs. isolated memory (whether agents share state or maintain their
  own), message-passing (how agents communicate), and tool-use loops (how an agent
  decides when to call a tool vs. reason further). These concepts have established
  names in the field — use them, and explain what each one means in the context of
  what we're building.

---

## Errors and Debugging
- When fixing a bug, always explain: what the bug was, why it caused the problem,
  and what the fix does differently. Don't just patch silently.
- If a fix involves a non-obvious workaround (e.g., a quirk of a library), call
  that out explicitly so I know it's intentional.

---

## Step-by-Step for Larger Tasks
For tasks that span multiple files or steps, work incrementally:
1. Complete one logical unit at a time.
2. After each unit, give me a brief "checkpoint" summary: what was just built,
   how it connects to what came before, and what comes next.
3. Don't proceed to the next unit until I've confirmed I'm ready.

---

## Breaking Down Tasks
- If a task feels large or complex, don't try to solve it all at once. Break it into
  the smallest logical sub-problems and solve them one at a time.
- Name each sub-problem clearly so I can track where we are in the overall plan.
- If you're going to touch more than two or three files for a single task, stop and
  propose a breakdown first. Large multi-file changes are hard to review and learn from.

---

## Testing
- After writing any non-trivial function or module, write tests for it.
- Prefer a test-first approach when possible: write a test that describes the expected
  behavior, confirm it fails, then write the code to make it pass. This gives me
  something concrete to read and understand before the implementation exists.
- When writing tests, add comments explaining *what scenario* each test is covering
  and *why* that scenario matters — don't just name the test `test_function_works`.
- If a test involves a non-obvious setup (mocking, fixtures, dummy data), explain
  what that setup is simulating and why it's necessary.

---

## Avoiding Overcomplicated Code
- Default to the simplest solution that works. Do not add abstractions, helper classes,
  or extra layers unless they are clearly necessary.
- If you've written something that feels clever or dense, offer a simpler alternative
  and let me choose.
- If I ask "why did you add this?" treat it as a signal to reconsider, not just explain.
  The answer might be that it's not needed.
- Do not make changes I didn't ask for. If you notice something unrelated that could
  be improved, mention it as a suggestion rather than silently fixing it.

---

## What I Don't Want
- Don't silently make significant architectural decisions.
- Don't skip docstrings or inline comments to save space.
- Don't use overly clever or compressed code when a more explicit version would be
  clearer. Readability and learnability take priority over conciseness.
- Don't assume I know what a pattern or tool does just because it's common —
  if it's the first time it appears in the project, explain it.
- Don't make unrequested changes. Scope your work to exactly what was asked.

---

## Preferred Stack and Frameworks
These are my starting-point preferences based on prior familiarity. Default to these
unless there is a specific reason a simpler or better-suited alternative exists for
the task — in which case, name the tradeoff explicitly and let me decide.

### Agent and LLM Pipelines
- I have prior experience with **LangChain / LangGraph** and can read and debug their
  patterns, so they are a reasonable default when a project genuinely benefits from
  a framework — complex state machines, multi-agent coordination, or built-in memory
  and tool-use abstractions.
- However, LangChain/LangGraph are not required and should not be the automatic
  choice. For simpler agent workflows, raw API calls with a lightweight loop are
  often cleaner, easier to understand, and easier to debug. Before reaching for
  LangGraph, ask whether the project actually needs it. If it does, explain why.
  If it doesn't, suggest the simpler path.

### Model Selection
- **Use the lightest model adequate for the task.** Do not default to the largest
  or most capable model unless the task genuinely requires it. For tasks like
  LLM-as-judge, classification, routing, or summarization, a smaller model is
  usually sufficient and cheaper to run. When suggesting a model, explain why
  that capability level is appropriate for the specific use case.

### Frontend and Hosting
- **Cloudflare** is my preferred hosting platform for frontend projects. If a
  project needs a simple frontend or static site, default to Cloudflare Pages.
  For more complex backend requirements, flag what those requirements are and
  suggest the simplest hosting approach that meets them.

### When to Deviate
If you believe a preference above is a poor fit for the current project, say so
directly — explain what the problem is and what you'd suggest instead. Do not
silently use a different tool, but also do not blindly follow a preference when
it would produce unnecessarily complex or fragile code.
