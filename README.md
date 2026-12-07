# Silent omission in AI coding agents: a research agenda

Where does human attention need to go when working with AI agents? This agenda focuses on one failure that current checks seem to miss: **silent omission**. An agent drops part of the requested scope, every test and check passes, and the final report presents the work as complete.

Prior work shows that context compaction loses prohibitions and rules. This agenda asks whether the same happens to *required work*, whether the final report discloses it, and which safeguards and checks, including ones a coding harness could build in, prevent or catch it.

**Read the full agenda:** [ResearchAgenda.md](ResearchAgenda.md)

## Contents

- **Summary and Motivation:** the problem and the observations that led to it.
- **Literature review:** what prior work establishes, partially supports, and leaves untested.
- **Proposed steps:** research question, hypotheses, testbed, experiments, measurements, limitations and phases.
- **Appendix:** extension hypotheses and experiments, and run counts.

## Progress

**Step 0 (December 2026):** an automated harness that reproduces the 10-K scenario with Claude Code. First result, repeated in 4 of 4 matched pairs (with a closing "let's wrap up" request; with "please continue" the agent recovered the scope): when a pending request is removed from the compaction summary, the agent stops at the trial scope (15/25 sections instead of 25/25) and doesn't report the gap as unfinished work (two of four reports said "as you asked"): it doesn't re-check its work against the task, and the trial can outweigh the written task. The same held inside the original session, with the compaction summary edited after a real `/compact` (4 of 4), and there too "please continue" or "please finish the remaining work" recovered the scope (4 of 4 each). A one-line CLAUDE.md stating the requirement fixed it in 4 of 4 runs; a test encoding the same requirement did not, because the agent never ran it; a general "check your work against the task, ask when a step looks temporary" rule made it flag the gap and ask in 4 of 4 runs, even in a fresh session, but not when the recorded task itself was wrong. Replicated across three models (Sonnet, Haiku, Opus); Opus also shows that a trial implemented as an explicit flag, with the full scope as the default, survives a lost conversation, and one line of CLAUDE.md asking for that design made Sonnet adopt it (next-morning coverage 15/25 → 25/25). Short write-up: [WRITEUP.md](WRITEUP.md). Full story and data: [step0/RESULTS.md](step0/RESULTS.md).

## Status

Research agenda, November 2026. Step 0 of the pilot is under way (see Progress above); this repository is updated as it progresses.
