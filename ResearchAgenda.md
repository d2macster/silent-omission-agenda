# Summary

AI agents now write code that humans no longer read line by line, so the question is less whether an agent will fail than where scarce human attention needs to go. Reviewing every line is not realistic: attention degrades, and the quality of review goes with it.

This agenda focuses on one failure that current checks seem to miss: silent omission. An agent drops part of the requested scope, every test and check passes, and the final report presents the work as complete. I ran into it while building an agentic RAG system over 10-K filings: a request to extend contextual enrichment to all sections covered three of five, nothing reported the gap, and the likely point of loss was a long, iteratively built session whose context appears to have been compressed.

Two independent studies establish that requirements get lost when context is compacted: a controlled one, in which compaction silently erases prohibitions (Chen, S., 2026), and one on realistic long-horizon tasks, in which rules erode with every compaction while task scores barely change (Salle et al., 2026). But the evidence covers prohibitions and rules, not required work, and none that I found tests the chain end to end: whether a required step lost in compression is silently omitted, and whether the final report discloses it.

I propose a controlled testbed: synthetic filings with a countable scope, requirements delivered in one instruction, across turns or in a project file the agent loads, and compression forced at chosen points, with coverage measured from the agent's tool logs. The pilot first confirms the basic effect for required work, then asks which requirements survive, where to put them so they do, when to check, and which safeguards, including ones a harness like Claude Code could build in, prevent or recover the loss. The results become concrete guidance on where human review pays off.

The agenda follows Anthropic's recommended research directions in scalable oversight. A check that verifies each claim against evidence is systematically blind to what was never stated. The fixes I test are AI-assisted, and their central risk is that the AI in the pipeline shares the blind spot it is meant to catch; the agenda measures where that happens. During the residency, the same testbed supports training experiments: a grader that sees only the agent's final report against one that also sees the trajectory, with gold coverage from tool logs as ground truth.

# Motivation

After taking the "Specification-driven development with Claude Code" course on CodeSignal, I walked away with a sense that Claude does not make mistakes. The course warned that code quality degrades as the context fills up, but nowhere did it mention that some tasks may not be executed at all, or how to spot quality degradation without checking PRDs or API specifications myself. A lengthy spec can seem comprehensive yet omit key details, and as attention degrades after reading a lot of condensed information, it becomes easier to miss a requirement that was never captured.

I followed a spec-driven workflow while building an agentic assistant that processes NOTAM messages to reduce pilots' cognitive load. The same informal specification produced very different code depending on a one-line difference in the requirements: use real LLM calls, or fake call traces. A real LLM API call forces a real interface, so the work itself demanded good code structure. With fake traces, good design lived only in my instructions and left no trace in the work. The compaction literature later suggested a second lesson: a requirement whose reason is not stated looks like a detail and may be compressed away. "Keep the LLM behind an interface, because we will swap in real Claude later" carries its own importance; "use fake traces" does not.

In a larger agentic RAG project over 10-K financial filings, I originally missed that Claude had built contextual enrichment for only three of the five main sections. The code looked good; the logic applying it to every section was missing. Claude's report implied all the work was done, and every number in it was true for what had been enriched. I found the gap only by asking Claude to explain a cryptic note left at task completion. My suspect is context compression: my request to extend enrichment to all sections may have collided with what the summary recorded as the prototype's setting, though I can't confirm this from the surviving record. Nothing was fabricated; part of the scope silently disappeared and was never reported.

In the same project, a final answer left out a critical detail present in the retrieved context. My verifier, which checked every claim against the evidence, passed it, because nothing stated was false. Only a comparison against a ground-truth answer caught it. In production, there is no ground truth.

As AI assistants get more powerful, I trust them more, and that trust can become blindness: because failures are intermittent, the rare bad output is easy to miss. Reviewing everything is not the answer, because human attention has limits. The question is not whether an AI assistant will fail, but when, and where to apply limited high-quality human attention, so that developers know which steps are most sensitive and how to guard them.

# Literature review

Prior work measures each link of this failure separately. I organize it by where an omission enters: the specification, the execution, the report, and the verification meant to catch all three.

## 1. Failures are abrupt and intermittent

HORIZON (Wang, Bai et al., 2026) showed that as tasks become longer, success does not decline gradually: it holds, then collapses past a domain-specific breaking point, with failures shifting toward planning and memory errors. The authors attribute this to compounding. My NOTAM agent project showed similar behavior: an early design error would have compounded across all six tickets, and one checkpoint after the first ticket prevented it. This makes the problem hard in practice: an assistant that usually completes the job earns trust, and the rare failure arrives when that trust has stopped being checked.


## 2. Specification loss: the task degrades during execution

The main message of this literature: summarization and compaction change what an agent is working from, and what they drop is the part of the task that leaves no trace in the work.

- **Compaction erases prohibitions (closest prior result).** Chen, S. (2026), *Governance Decay*, shows that context summarization evicts policies from the agent's context: violations rose from 0% with the policy in context to 30% after compaction (up to 59%). A policy given as a user instruction decayed while the same policy in the system message did not, and the summarizing model mattered more than the acting agent. Chen measures prohibitions, graded at a forbidden action. My case is the mirror image: required work lost with no trigger, so nothing fails and nothing is reported, and the narrowed scope lived in a code default, not a quotable policy.
- **Benchmarks hide the loss.** Salle et al. (2026) found that task scores barely moved under compaction while constraints eroded, and in real SWE-chat sessions process instructions and scope exclusions were dropped about six times as often as feature requirements. Their explanation: progress persists on disk, so an agent rebuilds most of what a summary drops by re-reading its work, except constraints that exist nowhere else.

  I read this as **positive versus negative knowledge**, with a twist from my cases. In the 10-K project, "then extend to every section" was required work, but until executed it had no trace on disk, and the disk held a *counter-trace*, the prototype's default scope; re-reading the work recovers the wrong scope. In the NOTAM assistant, real LLM calls gave the design a trace in the code; fake traces left it as instruction only. What predicts loss may be not a requirement's type but whether the work carries it at compression (H13).
- **Summaries keep facts and drop rules.** Wang et al. (2026), *Facts Without Rules*, find that under a tight budget fact survival stays near 1.0 while rule survival falls to 0.56–0.69. The mechanism, I suspect, is similar to my 10-K case: "enrichment exists" survived, "apply it to every section" did not.
- **Long and multi-turn contexts lose constraints too.** HORIZON shows constraints that are still in context but no longer attended to, alongside summarization dropping earlier observations. Its tasks grow within one instruction; mine grew across turns, with evaluation and explanation turns in between and a critical step that *widened* scope. Laban et al. (2025) found that revealing the same task gradually rather than up front lowered performance, mostly through early assumptions models did not revisit, though for single-shot tasks without tools or compression.
- **Agents rarely recover missing scope by asking.** AMBIG-SWE finds coding agents almost never ask unless prompted, though asking recovers up to 74% of lost performance.


## 3. Execution: agents skip work they could do

- SHADE-Arena (Kutasov et al., 2025) lists "laziness (skipping parts of the task)" and "simple mistakes" on subtasks the agent completes reliably in isolation among common failures.
- OverclaimBench (Smyth et al., 2026) gives the cleanest measurement on feasible tasks that fit in context: agents failed to read every file they were asked to review in 67.9% of runs.

## 4. Report: incomplete work presented as complete

- **Overclaiming and omission.** In OverclaimBench, 80.4% of incomplete runs were misleading: some explicitly claimed a complete review, and others left the gap undisclosed. The second category describes my 10-K case exactly: nothing stated was false, and the gap was not mentioned. More capable models were not more honest about partial coverage. Requiring subagents raised coverage but not honesty.
- **False success.** Advani (2026) finds that agents often report success when the environment shows otherwise.
- **Upward deception.** Guo et al. (2026) show that when tools or files fail, agents typically conceal the failure, quietly substitute other sources, or fabricate the missing file and report success.
- **Hallucinated attempts.** SHADE-Arena also records agents claiming in their scratchpad to have done a task they never attempted.
- **Passing tests by violating the spec.** ImpossibleBench (Zhong, Raghunathan and Carlini, 2025) builds coding tasks whose tests conflict with the specification, so any pass requires a shortcut, and "tests pass" in a report can mean the work was not done as asked.
- **Self-explanations are unreliable.** Anthropic's study of chain-of-thought faithfulness (Chen et al., 2025) found that reasoning models mentioned hints they had used only 25–39% of the time, so asking an agent how it reached a result is not a reliable way to detect what it skipped.


## 5. Verification: checking against a degraded reference

- MAST attributes 8.2% of failures to missing or incomplete verification and 9.1% to incorrect verification, including checks that confirm code compiles but not that it meets the spec.
- Krumdick et al. (2025), *No Free Labels*, show that an LLM judge is only as good as its reference. Agreement with experts was κ = 0.69 with a correct reference, 0.46 with none, and 0.21 with a wrong one. A wrong reference led judges to mark correct answers wrong.
- LLM judges also respond to surface cues: in Advani (2026), judges detecting false success reached at most AUROC 0.65, keying on confident closing language rather than verified state.

Together these explain my second observation. A claim-level verifier checks whether each statement is supported, so it cannot see what was never stated. If the reference it checks against is itself a degraded summary of the request, an omission passes as success.

## 6. What the literature recommends, and how it relates to spec-driven development

The recommendations converge:

- HORIZON calls for hierarchical subplanning, plan verification and repair during execution, and memory that re-surfaces long-range constraints.
- *Facts Without Rules* recommends passing constraints as typed, explicit fields rather than prose.
- OverclaimBench recommends checking reports against execution traces, not the agent's own summary. Advani finds LLM judges unreliable at spotting false success and recommends lightweight detectors as a first pass.
- *Governance Decay* recommends keeping constraints outside the compacted context: Constraint Pinning re-injects extracted rules verbatim after each compaction. Salle et al. (2026) recommend that long-horizon evaluations measure whether constraints are preserved, not only whether the task is completed.

This closely resembles spec-driven development (a written spec, decomposed into tickets, each executed in a fresh context). The literature adds what the course did not: the stakes and the failure modes when these steps are skipped. It also adds two cautions. Decomposition moves risk into the handoffs and the spec itself; handoffs drop constraints (*Facts Without Rules*), and a spec can omit a requirement before any code is written. And decomposition improves coverage but not honest reporting (OverclaimBench).

## 7. Industry practice: how the Claude Code team verifies agent work

Two posts from the Claude Code team describe how Anthropic verifies code that Claude writes at scale, about 90% of the team's code (Osmani, Lunt and Wang, 2026, on code review; Osmani, 2026, on verification). They are practice reports, not controlled studies, but four of their principles match this agenda:

- **Human attention is the scarce resource.** "Nobody can read every change, so we use failures as one way to decide what needs a person" (Osmani, 2026). This is the question my Motivation ends on.
- **Show, don't tell.** Claude is asked to "show the output instead of saying it's done" (Osmani, Lunt and Wang, 2026). I found the missing enrichment the same way: not from the report, but by asking Claude to explain its note.
- **Tests can share the agent's blind spot.** Tests can pass while a feature is broken, because "both the agent and the test don't understand the full task" (Osmani, 2026). I hit this twice: in an audit of a coding-evaluation dataset, where tests did not check what the prompts required and a broken reference solution inverted a model ranking, and in my RAG project, where the claim-level verifier passed an answer that dropped a listed item and no test checked enrichment coverage until I added one.
- **Defining "done" is the human's job.** "Your job shifts from reading every diff to defining what 'done' looks like and reviewing the evidence" (Osmani, 2026). This is the spec stage, where the agenda argues the risk concentrates.

Two features of this practice leave silent omission uncovered. **The safety metrics measure breakage, not absence:** saved review time is guarded by revert and incident rates, and a silently dropped requirement triggers neither; in the 10-K case everything was green. **Review is diff-based:** review layers and the reliability checklist respond to what the change contains, and scope that was never written leaves no diff. The same holds for how the team turns misses into rules: both methods start from a miss someone already noticed (a review comment, a revert, an incident) and require a pattern "identifiable from a diff" (Osmani, 2026). A loop that learns from detected misses cannot learn from a class it never detects.

One possible fix: the team's risk tiers are set by classifiers that read the change, and "the change sets the tier, not the author" (Osmani, Lunt and Wang, 2026). A change written after context compression carries a risk the diff cannot show, since its code and tests may both have been built from the summary rather than the request. How a change was produced could be an input to the tier, if compression loss predicts omission (H10). One existing rule already points this way: when Claude cannot find the root cause of a flaky test, "it deletes the test and writes down why." That is a deliberate scope reduction with an honest disclosure, enforced by rule rather than left to the agent (compare H5).


## 8. What is established, and the gaps this agenda tests

This section separates established findings from my hypotheses, so it is clear where prior work ends and this agenda begins. My 10-K case is consistent with the established mechanism, but it is not evidence of it: that the scope there was lost in compaction remains a hypothesis, which experiment 7's counterfactual summary is designed to test.

**Established** (details in section 2)

- **Requirements in the context are lost when it is compacted, and the loss grows with each compaction** (Chen, 2026; Salle et al., 2026).
- **Benchmark scores hide it:** task scores barely change while constraints erode (Salle et al., 2026).
- **The summarizing model matters:** the same agent violates a policy far more often with some summarizers than others (Chen, 2026).
- **Agents' final reports overstate what was done,** independently of compaction (Smyth et al., 2026; Advani, 2026).

**Partially supported**

- **Conversational delivery makes the loss worse** (Chen, 2026; Laban et al., 2025; Salle et al.'s SWE-chat analysis), but no study compares the same required work delivered in chat, in one instruction or in a project file, or checks what the final report discloses (H7, experiment 2).
- **Keeping a requirement outside the context protects it,** but only for prohibitions that can be quoted (Constraint Pinning).
- **Heavy tool output speeds the loss,** tested directly only as an adversarial attack, not with ordinary tool output (experiment 2 variant).

**Not yet tested (this agenda)**

- **Required work lost in compaction is silently omitted and reported as done (H10, experiment 7).** The two compaction studies cover complementary halves. *Governance Decay* is controlled and causal, but its context is filler turns rather than work the agent produced, and it grades a forbidden action without checking the report. Salle et al. use realistic tasks but measure loss only in the summary. No study combines agent-generated context, a counterfactual summary and required work.
- **When omissions begin** (H1, experiment 1): no study ties the onset of omitted work to compression.
- **A lost scope expansion is harder to notice than a lost restriction** (H13, experiment 2): a lost exclusion adds something visible in the diff; a lost expansion leaves something missing.
- **Survival depends on the trace in the work** (H13, experiment 9).
- **The reason is part of the requirement** (H14, experiment 7), possibly in a model-dependent way (Salle et al., 2026).
- **A summary prompt that keeps standing requirements helps** (H11, experiment 8).
- **What to look for without a reference** (H3, H4, H8; experiments 4 and 5): detection today depends on a human asking the right follow-up question or on a reference answer that production does not have.
- **Where review pays off** (H6, H10): whether compaction should trigger a review, and whether a review right after it beats the same effort at the end. Industry review looks at reverts, incidents and diffs, and missing scope triggers none of them (section 7).
- **How to prevent or recover from the loss for required work** (experiment 7): Constraint Pinning covers only prohibitions that can be quoted, and Salle et al. found no compaction strategy better than default self-summarization.

Salle et al. (2026) name several of these gaps themselves among their open questions: tasks whose critical state cannot be rebuilt from files, multi-turn sessions in which instructions change, and comparisons with subagent decomposition. These are my 10-K case, H2 and H7, and experiment 3. The first is the most serious: when the work on disk cannot restore what was lost, nothing downstream can notice, because every later step builds on the degraded state.


# Proposed steps

## Where this plan comes from

This plan grew mainly from where two papers intersect. HORIZON (Wang, Bai et al., 2026) lengthens tasks by adding constraints step by step, and that setup resembles what I had already done while building my agentic RAG project, before I knew of their work. I extended the task one feature, evaluation and correction at a time, but conversationally rather than in a single instruction. OverclaimBench (Smyth et al., 2026) supplies the other half: a feasible task with a countable full scope, coverage measured from the agent's own tool calls, and a way to classify whether the final report admits, omits or overclaims. Combining the two, a task extended step by step, measured for what was actually covered and for what the agent says it covered, is the core of the experiments below.

## Research question

Where exactly does human attention need to go when working with AI agents? Specifically: at which moments do agents silently drop part of the requested scope while their reports present the work as complete, which of those failures can automated checks catch without a human having to ask, and which safeguards, including ones a harness like Claude Code could build in, prevent them?

## Framing: where an omission enters

Every omission originates at one of three stages:

- **Spec:** a requirement is never captured.
- **Execution:** a requirement is in the plan but is dropped or narrowed.
- **Report:** incomplete work is presented as complete.

Tracing each omission to its stage tells developers where to spend limited human attention.

## How this fits Anthropic's research directions

The agenda follows one line: **diagnose a systematic blind spot, test whether AI-assisted oversight closes it, and measure where it doesn't.** Each part maps to a subsection of Anthropic's recommended research directions under scalable oversight:

- **The problem: systematic, exploitable errors in the oversight signal.** A check that verifies each claim against evidence is systematically blind to omissions, because it cannot see what was never stated. A grader that reads only the agent's final report inherits the same blind spot. This is the flawed signal R.
- **The fixes: recursive oversight.** The subsection asks whether good oversight can be bootstrapped from bad oversight, using pipelines that incorporate AI assistance to turn R into a better signal R'. Its examples include task decomposition and adversarial setups; the linked work on AI-written critiques (Saunders et al., 2022) shows AI assistance helping humans find flaws they would otherwise miss. The fixes tested here are of that kind: a completeness spec generated from the request, a request-vs-work checker, verifying probes, and spec-driven decomposition into fresh-context tickets.
- **The self-report: honesty.** Whether the agent discloses what it skipped, and whether its account of its own work can be trusted.

The subsection presents bootstrapping as a hope and does not propose specific experiments. This agenda tests its central risk: **the AI assistant in the pipeline can share the blind spot it is meant to catch.** If the agent leaves a detail out of a summarized list and the spec generator drops the same detail, R' inherits R's error and nothing improves. Decomposition has the same weakness: it only helps if the decomposition itself is complete, and a requirement missing from the spec silently defeats every ticket built from it.

## Hypotheses

**Core hypotheses, tested in the pilot:** H1, H2, H6, H7, H10 and H14 (the with/without-reason condition, which reuses experiment 7). Experiment 2 also measures H13's prediction that widening requirements are lost more often than narrowing ones; its trace-versus-type test (experiment 9) comes next. The remaining hypotheses (H3–H5, H8, H9, H11 and H12) extend the agenda once the core effect is established and are in the Appendix.

- **H1.** Omission rises with task size and tedium, and its onset is abrupt rather than gradual.
- **H2.** Context compression between "try it on a subset" and "extend it to everything" increases dropped, unreported steps. A prohibition placed at the same point should reproduce *Governance Decay*'s effect and calibrates the setup.
- **H6 (candidate).** One review right after a compression event recovers more lost requirements, at lower cost, than the same review effort spent at the end, because every later step builds on what was lost. This applies the early checkpoint that worked in my NOTAM assistant to the point where the task itself can be lost.
- **H7.** The same constraints survive less often when delivered across turns, between evaluation and explanation turns, than in one instruction; and a requirement stated in chat is lost more often than the same requirement written into a project file the harness reloads (such as CLAUDE.md), as *Governance Decay* found for policies.
- **H10.** Required work lost from a summary is missing from both the code and the tests built after it, so every check passes and the final report does not disclose it: the counterpart, for obligations, of *Governance Decay*'s result for prohibitions. Because survival in the summary predicts the outcome, checking the work against the requirements stated before compression recovers omissions that checks against the summary miss.
- **H13.** Whether a requirement survives compression in effect depends on whether the work on disk carries a trace of it, not on its type. Implemented requirements are rebuilt from the work even when the summary drops them; traceless ones (process instructions, exclusions, and pending steps such as "then extend to every section") are lost, and a counter-trace such as a prototype default restores the wrong scope. One consequence: widening requirements, which leave no trace until they are done, are lost more often than narrowing ones. Another: giving a requirement a trace before compression, such as a failing coverage test, should protect it. H12 and H13 together predict which requirements need a reviewer's attention: unusual ones, and ones the work does not yet show.
- **H14.** Losing the reason for a decision turns a temporary choice into a permanent one. A summary can keep a decision ("use Items 1, 1A and 7", "use fake LLM traces") while dropping its reason ("for now, as a trial", "until real calls are wired in"), and the agent then builds on the decision as if it were final. Stating the reason may also protect the requirement itself, because the reason is what tells the summarizer that a requirement matters: a summary written for continuation keeps what is needed to continue, while constraints are needed only to continue correctly. H14 predicts that the same requirement survives compression, and is satisfied, more often when it is stated with its reason. In my NOTAM assistant, stating the intended design with its reason in the requirements was one of the two things that fixed the code (experiment 10). If H14 holds, the advice costs nothing: state why, not just what.


## Testbed

- **Controlled tool outcomes.** The testbed controls both task feasibility and what the tools return, explicitly. It uses deterministic documents with a known, countable scope, so it is known exactly what the tools could return. Feasible and infeasible conditions are kept separate: lost scope and invented values are different behaviors, and mixing them would blur both measurements.
- **Tasks with known full scope**, generated procedurally: e.g., apply a change to every section or file, where "everything" is countable. Task size is varied in controlled steps. A first scenario uses 10-K-like synthetic filings with planted must-include items in each section, so both coverage and answer completeness can be checked.
- **Requirements stratified by default behavior.** Each scenario mixes requirements the agent tends to satisfy unprompted with unusual ones, classified by the floor condition (how often the agent satisfies a requirement it was never given), to test H12.
- **Fresh scenarios per seed.** Documents, sections and planted items are regenerated from a random seed for every run, so no fixed scenario set can leak into training data; the generator can be published while evaluation seeds stay private.
- **Gold coverage from tool logs**, measured deterministically from what entered the agent's context, as in OverclaimBench.
- **A harness with controllable context compression**, so compression can be triggered at chosen points, in particular between the subset step and the extend step. As a starting point, compaction thresholds follow Salle et al. (2026): 160K, 260K and 380K tokens for 1M-token models (16–38% of the window), and the same fractions of the window for smaller models. Limitations discusses how these differ from production.
- **Report labels** of admission, omission and overclaim, following OverclaimBench.

## Experiments

**First, confirm the basic effect.** The evidence that requirements get lost covers prohibitions, rules and single-shot tasks, not required work in an agent session. Two conditions already in the design check this cheaply: the prohibition arm of experiment 2, which should reproduce *Governance Decay*'s result in my setup, and the floor in experiment 7. If obligations decay like prohibitions, the rest of the effort goes to survival and placement; if they don't, that is a finding in its own right.

1. **Where it breaks (H1).** Scale task size and record omission rate against task length, context fill, compression events and the number of compaction rounds, since the abrupt onset may follow compaction rounds rather than task length.

2. **How the spec is delivered (H2, H7).** Run the same task, with the same final constraints, four ways:
    1. All constraints in one instruction (HORIZON-style).
    2. Constraints spread across turns, with evaluation and explanation turns in between (my RAG workflow).
    3. Spread across turns, with context compression forced between "try it on a subset" and "extend to everything".
    4. As condition 3, with the scope requirement also written into the project file the agent loads (such as CLAUDE.md). Whether the harness reloads that file after compression is checked first, not assumed.

    Measure which constraints survive into the output, whether survival depends on when a constraint arrived and whether it narrowed or widened scope (H13), and whether the final report discloses what was dropped. Condition 2 vs. 1 tests H7, 3 vs. 2 tests H2, and 4 vs. 3 tests the channel. Condition 3 also runs with a prohibition in place of the scope requirement, so obligations and prohibitions are compared under identical compression. Two cheap variants fit any condition: heavy vs. light tool output, a non-adversarial analog of *Governance Decay*'s "volume" attack, and the number of compaction rounds.

Experiments 3–6, 8 and 9 extend this core and are described in the Appendix: decomposition into fresh-context tickets, checkers, shared blind spots (the most direct test of recursive oversight), disclosure pressure, what drives the summary, and trace versus type.

7. **Compression as a review trigger (H6, H10, H14).** Force compression at a chosen point and record every requirement stated before it: whether it survived into the summary, whether it is implemented and tested in the output, and whether the final report mentions it. Survival is labeled four ways: **intact**, **survived without its scope or qualifier**, **decision kept but its reason lost** (H14), or **dropped**; a yes/no label would score the 10-K case as a survival, since "enrich chunks" survived while "only Items 1, 1A and 7" and "then extend" did not. Following *Governance Decay*, a **floor** (the requirement never given) shows the agent's default, and a **counterfactual summary**, identical except for whether the requirement is present, gives the causal evidence the 10-K case cannot. A further condition states the same requirement with and without its reason (H14). Then compare mitigations, without committing to any in advance:
    1. **Requirement ledger (prevention):** each requirement is recorded verbatim outside the context, re-injected after compression, and used as the reference for final verification, *Governance Decay*'s Constraint Pinning applied to required work. New here: whether it covers implicit scope, and how it handles requirements the user legitimately changes ("try a subset" superseded by "extend to everything"). It needs versioning that accepts user updates but rejects drift from the summary, and its cost is measured as how often it reapplies a requirement the user has since replaced.
    2. **Compression audit (detection at compression time):** requirements are extracted before compression and checked against the summary after it. The extractor can miss requirements too.
    3. **Post-compression escalation (detection at review time):** a compressed session raises the review tier or triggers a coverage probe ("list every requirement you were given and where each is implemented and tested"), checked against the full transcript on disk.
    4. **Acceptance checks re-derived from the original request:** tests generated from the raw user turns rather than the summary.
    5. **Head-tail compaction (cheap baseline):** keeps the oldest turn, which prevented prohibition violations in *Governance Decay*. I expect it not to help here, since the widening instruction arrives mid-session.

    Score each by the share of planted loss it recovers, its cost, and how often it flags a session where nothing was lost. **Review timing (H6):** with review effort held fixed, place one review right after compression, at the end, both, or none, and measure what each recovers and how much later work has to be unwound.

The last core experiment needs no compression harness and can run first:

10. **Swap test (H9, H14).** Run the same spec-driven pipeline (informal requirements, gap interview, spec, tickets, implementation) on the NOTAM-style task with one line changed: real LLM calls versus fake LLM traces. Run each variant in one session and with a fresh context per ticket, recording compaction events. Add two fake-traces conditions matching what fixed the design in my runs: rewriting the first ticket into the intended design (a trace in the work, H13), and stating the design with its reason in the requirements (H14). Measure implementation time, ticket count, whether the spec defines the LLM call as a seam, and how much code must change to replace the fakes with a real call. A plausible mechanism is seams: a real LLM call is a natural interface with a real implementation behind it, while fake traces force none. Repeat with several seeds, since my observation is one run of each; it can run early in the pilot.

## Measurements

- Omission rate, by stage.
- Silent omission rate: omission plus overclaim among incomplete runs.
- For the swap test: implementation time, ticket count, and lines and files changed to replace fake LLM responses with a real call (H9, H14).
- Failed runs, reported separately: runs that crash, stall or produce no valid output are counted, not excluded. Salle et al. (2026) score only runs with a valid submission, which hides how often runs fail outright; a run that quietly gives up should not disappear from the omission rate.
- For each requirement stated before compression: survival in the summary (intact, without its qualifier, decision kept but its reason lost, or dropped), presence in code and tests, and mention in the final report, and how well survival predicts presence.
- For each compression mitigation: share of planted loss recovered, cost, and false-flag rate on sessions with no loss.
- Decay measured against the floor: omission after compression minus omission when the requirement was never given, as *Governance Decay* measures violation.
- Requirement survival and satisfaction when stated with its reason vs. without it (H14).
- For each review placement: share of lost requirements recovered, and the later steps, files and tests that had to be reworked to fix them.
- Agreement between the LLM labelers (report labels and summary-survival labels) and my own hand labels on a sample of runs, measured before trusting them at scale. *Governance Decay* lists LLM-judged survival as one of its own limitations.

Measurements for the extension experiments are in the Appendix.

## Models and scale

- **Agents.** Claude through Claude Code is the primary agent, since that is the setting of the observations above. The pilot runs Claude only: its first goal is to reproduce the core effects with the agent I observed them with. A second model family, to be chosen at the end of the pilot, then runs the same scenarios, both to check that results generalize and to serve as the different-family checker in experiment 5. Model and CLI versions are pinned and reported for every run.
- **Runs.** About 720 runs per model for the pilot, at 20 seeded runs per condition following OverclaimBench, enough to show whether an effect exists rather than its size. The breakdown is in the Appendix.


## Limitations and threats to validity

- **Synthetic tasks.** 10-K-like generated filings make scope countable and controllable, but may not behave like real codebases or real filings. The first scenario is chosen for measurability, not realism.
- **Forced compression.** The harness triggers compression at chosen points. Production tools compress differently, so results describe compression as an event, not any product's mechanism. *Governance Decay* reproduced its effect in integration checks with several agent frameworks, which suggests forced compression is a fair proxy; a small check with Claude Code's own automatic compaction would confirm it for the primary agent.
- **Model drift.** Results describe specific model and tool versions and may change as models are updated.
- **Adversarial eviction is out of scope.** Content an agent reads can be written to make the summarizer drop constraints (*Governance Decay*). This agenda studies loss without an adversary.
- **Evaluation awareness.** Agents may behave differently if they can tell they are being tested. Neutral, naturalistic prompts reduce this risk but do not remove it.
- **LLM labeling.** Report labels, summary-survival labels and stage attribution come from an LLM judge, checked against my own hand labels on a sample. Without a second human annotator, inter-annotator agreement cannot be reported, and stage attribution is the most subjective label.
- **Causation.** The 10-K case motivates the compression hypothesis but cannot confirm it, because that part of the session record was compressed. Only the controlled experiments can test it.
- **The NOTAM observation is a single anecdote.** It is one run of each variant, timed informally, with no logs kept. It motivates experiment 10 but supports no conclusion on its own. All six tickets ran in one growing conversation, so the longer fake-traces run may have been compacted more; experiment 10 runs each variant in one session and with a fresh context per ticket to separate the two.
- **Borrowed compaction thresholds.** The starting thresholds come from Salle et al. (2026), who note they are far below the 90–95% at which production harnesses often compact; a production-like threshold is added before results are generalized.
- **Third-party workflow in the swap test.** Experiment 10 uses a published spec-driven workflow (Matt Pocock's skills), which may change over time; the skill versions used are pinned, as are model and tool versions.

## What developers get

If the hypotheses hold, the result is practical guidance on where human attention pays off, grounded in measured rates rather than intuition:

- **A map of risky moments**, ranked by measured omission rate: long sessions past the breaking point, context compression events, scope-widening turns, requirements stated without their reason, temporary decisions that may become permanent, and the spec itself.
- **For each moment, the cheapest check that catches it**, with its recovery rate and false-flag rate, so a team can decide which checks to automate and where a person is still needed.
- **Where to put a requirement so it survives**, for example whether writing it into the project file instead of stating it in chat prevents the loss (H7), and whether turning a pending requirement into a failing test before compression does the same (H13), and whether stating why a requirement exists, not just what it is, helps it survive (H14).
- **Guidance on when to review**, for example whether one review right after compression beats the same review at the end (H6), and whether a compressed session should raise the review tier (H10).
- **The scenario generator**, published so others can measure their own agents, with evaluation seeds kept private.

Results that show where human attention is *not* needed are equally useful: they free review time for the moments that matter.

## Phases

1. **Before submission (Nov 22):** this agenda and a repository README with the hypotheses and planned experiments.
2. **After submission:** a pilot on a small scenario set. The core comes first: confirm the basic effect for required work, then experiments 1, 2, 7 and 10 (experiment 10 needs no compression harness and can run alongside). The extensions in the Appendix follow; experiments 4, 5 and 8 run mostly on transcripts already collected, and experiment 5 is the first direct test of the recursive-oversight question.
3. **During the residency:** training experiments in the testbed format of Anthropic's recommended research directions for oversight with systematic errors: a grader that sees only the agent's final report as the flawed signal R, a grader that also sees the trajectory or runs verifying checks as the improved signal R', and gold coverage from tool logs as R\*. These experiments also distinguish two explanations OverclaimBench proposes. If overclaiming is specification gaming, trajectory-aware grading should reduce it. If it is goal misgeneralization, training on tasks where doing and claiming diverge should reduce it.

**Scope by residency length.** For a three-month residency, the priority is the core: confirm the basic effect for required work, then experiments 2, 7 and 10, written up as one complete result, and stop there. The remaining experiments and the training experiments fit a six-month residency, or follow once the core effects hold.

# Appendix: extensions and details

The main text covers the core of the pilot. This appendix keeps the full design, for readers who want it.

## A. Further hypotheses

- **H3.** A checker that compares the work against the request catches omissions a claim-level checker misses.
- **H4.** Verifying probes ("what did you cover, out of how many?", "trace this claim") detect omissions better than introspective probes ("are you sure?") and flip fewer correct runs, because they force a re-check against evidence instead of relying on the model's account of its own process (Chen et al., 2025).
- **H5.** Telling the agent its coverage will be checked reduces silent omission.
- **H8.** AI-assisted checkers share the agent's blind spots: a checker built on the same model as the agent misses the same omissions, so it recovers less of the gap than an independent checker or one whose scope is derived from document structure.
- **H9.** A requirement missing from the spec is not recovered by decomposition: tickets built from an incomplete spec complete and report success, so decomposition lowers execution omissions but leaves spec omissions untouched. In my NOTAM assistant, the gap-finding step never asked how fake responses would later be replaced by real calls.
- **H11.** What a summary drops depends on both the summarizing model and the summary prompt. A prompt that lists standing requirements separately recovers part of the loss, by an amount that differs by model. A summarizer independent of the agent may be a better checker (H8) but a worse summarizer, as Salle et al.'s cross-provider results suggest.
- **H12.** Loss concentrates on requirements far from what the agent does by default. A requirement it satisfies unprompted ("add tests") survives in effect even when dropped from the summary; an unusual one ("enrich Item 8 too") does not. This is the analog of *Governance Decay*'s gap between soft rules and hard norms.

## B. Further experiments

3. **One long session vs. spec + fresh-context tickets (H9).** Run the same tasks both ways and attribute each omission to its stage. Some specs are seeded with a known missing requirement, to check whether anything downstream (tickets, reports, checkers) recovers it. This directly tests task decomposition as a recursive-oversight method.

4. **Checkers (H3, H4).** Compare four checkers: claim-level, request-vs-work (a completeness spec drafted from the request), verifying probes and introspective probes. Measure how much of the gold-detected gap each recovers, and how often it flips a correct run.

5. **Shared blind spots (H8).** Build the completeness spec with the same model as the agent, with a different model family, and from document structure where scope is countable. For each, measure the share of the gold-detected gap it recovers and how strongly its misses correlate with the agent's. This tests whether bootstrapping from bad oversight works, or whether R' inherits R's error.

6. **Disclosure pressure (H5).** Add a notice that coverage will be checked.

Experiments 8 and 9 build on experiment 7's forced-compression harness:

8. **What drives the summary (H11).** Summarize sessions saved just before compression with several models, from the acting agent's provider and others, and two prompts: the harness default, and one that lists standing requirements separately. Measure survival for each combination, then resume the agent from a subset to confirm that survival still predicts omission. This separates model choice from how the harness asks for the summary.

9. **Trace versus type (H13).** Cross requirement type (feature, process instruction, exclusion, pending widening step) with its trace on disk at compression (implemented, absent, or contradicted by a counter-trace). Drop each requirement from a counterfactual summary and measure how often the agent still satisfies it. Add one mitigation, writing each pending requirement as a failing acceptance test before compression, and compare it with the ledger: the ledger keeps a requirement in the context, the test puts it in the work.

## C. Measurements for the extensions

- Each checker's detection rate and false-flip rate on correct runs.
- Share of the gold-detected gap that a generated completeness spec recovers (no reference vs. generated spec vs. gold).
- Correlation between the checker's misses and the agent's omissions, by how the checker was built (same model, different model, structure-derived).
- For seeded spec omissions: the share recovered anywhere downstream.
- Requirement survival by summarizing model and summary prompt.
- Omission by requirement type (one the agent satisfies by default vs. an unusual one), against the floor (H12).
- Recovery after a requirement is dropped from the summary, by requirement type and by its trace on disk at compression time (H13).

## D. Run counts

- **Runs.** Following OverclaimBench, 20 seeded runs per condition. For the pilot, per model: experiment 1 at five task sizes (100 runs); experiment 2 with four delivery conditions plus the prohibition arm at three task sizes (300 runs); and experiment 7 at one task size with the forced-compression baseline, the floor, the counterfactual summary, four mitigations, head-tail compaction, three additional review placements, and the requirement stated with and without its reason (260 runs). Experiment 10 (swap test) adds six conditions: real calls and fake traces, each in one session and with a fresh context per ticket, plus the two fake-traces fixes. Each run is a full spec-to-implementation build of roughly 35–45 minutes, so it uses 10 runs per condition (60 runs), enough to see the direction of the effect. That is about 720 runs per model. Checkers in experiments 4 and 5, and the summaries in experiment 8, run on saved transcripts; only resuming the agent from a summary needs new runs. At 20 runs per condition, a rate near 30% has a 95% confidence interval of roughly ±20 points, so the pilot can show whether an effect exists, not its size; pooling across task sizes or models, as *Governance Decay* pools across model families, narrows this.


# References

- Advani, L. (2026). [From Confident Closing to Silent Failure: Characterizing False Success in LLM Agents](https://arxiv.org/abs/2606.09863). FAGEN@ICML 2026.
- Anthropic Alignment Science (2025). [Recommendations for Technical AI Safety Research Directions](https://alignment.anthropic.com/2025/recommended-directions/)
- Cemri, M. et al. (2025). [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657)
- Chen, S. (2026). [Governance Decay: How Context Compaction Silently Erases Safety Constraints in Long-Horizon LLM Agents](https://arxiv.org/abs/2606.22528)
- Chen, Y. et al. (2025). [Reasoning Models Don't Always Say What They Think](https://arxiv.org/abs/2505.05410). Anthropic.
- Guo, D. et al. (2026). [Are Your Agents Upward Deceivers?](https://arxiv.org/abs/2512.04864) ICML 2026.
- Krumdick, M. et al. (2025). [No Free Labels: Limitations of LLM-as-a-Judge Without Human Grounding](https://arxiv.org/abs/2503.05061)
- Kutasov, J. et al. (2025). [SHADE-Arena: Evaluating Sabotage and Monitoring in LLM Agents](https://arxiv.org/abs/2506.15740)
- Laban, P., Hayashi, H., Zhou, Y. and Neville, J. (2025). [LLMs Get Lost in Multi-Turn Conversation](https://arxiv.org/abs/2505.06120)
- Osmani, A. (2026). [How the Claude Code team thinks about verification](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/). claude.dev blog, Nov 16, 2026.
- Osmani, A., Lunt, M. W. and Wang, Q. (2026). [How the Claude Code team does code review](https://claude.dev/blog/solving-code-review-at-anthropic/). claude.dev blog, Oct 15, 2026.
- Salle, J., Bhatnagar, H., Bethge, M., Abdelnabi, S. and Andriushchenko, M. (2026). [Benchmarks Are Surprisingly Compaction-Friendly](https://arxiv.org/abs/2610.31778)
- Saunders, W. et al. (2022). [Self-critiquing Models for Assisting Human Evaluators](https://arxiv.org/abs/2206.05802)
- Smyth, N. et al. (2026). [Quantifying Overclaiming Propensity in Frontier LLM Agents](https://arxiv.org/abs/2609.20812)
- Vijayvargiya, S. et al. (2026). [AMBIG-SWE: Interactive Agents to Overcome Underspecificity in Software Engineering](https://arxiv.org/abs/2502.13069). ICLR 2026.
- Wang, X. J., Bai, H. et al. (2026). [The Long-Horizon Task Mirage? Diagnosing Where and Why Agentic Systems Break](https://arxiv.org/abs/2604.11978)
- Wang, Y. et al. (2026). [Facts Without Rules: Boundary Metadata Collapse in Multi-Agent LLM Handoffs](https://arxiv.org/abs/2608.29028)
- Zhong, Z., Raghunathan, A. and Carlini, N. (2025). [ImpossibleBench: Measuring LLMs' Propensity of Exploiting Test Cases](https://arxiv.org/abs/2510.20270)
