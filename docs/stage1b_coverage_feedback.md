# Stage 1b — coverage / complementary feedback (design only)

**Status: not implemented.** Stage 1a is mutate–score with virtual-union solve rate only. This document specifies Stage 1b so it can be built without reopening grammar debates.

## Goal

Help Shinka keep complementary arms the way z3alpha’s Stage-1 **greedy virtual cover** does, without coding greedy into the evolution loop.

Rudimentary story:

- Gen 1 portfolio `ABC` solves 20/30  
- Gen 2 portfolio `DE` solves the other 10  
- Gen 3 should be able to propose `[ABC_arm…], [DE_arm…]` (or merge survivors) and solve more via virtual union / deploy `par-or`

Aggregate `combined_score` alone rarely teaches that: a weak arm that uniquely solves five hard instances looks useless next to a strong parent.

## What Stage 1a cannot show

- Whether the LLM can *intentionally* preserve leftover coverage  
- Whether multi-arm wins are complementary vs lucky reshuffles of one strong solver  
- Fair comparison to z3alpha’s shortlist+greedy cover narrative

## What Stage 1b adds (same grammar)

Keep Stage 1a unchanged:

- `portfolio_arms` list of Then-chains  
- Virtual-union fitness (full per-arm timeout, early-stop)  
- Caps 4×5, no OrElse/TryFor/probes  

Add **LLM-visible feedback** derived from the last evaluated program(s), e.g. via Shinka `text_feedback` / `use_text_feedback=True`, or a short appendix injected into the task context:

1. **Leftover instances** — ids (or basenames) still unsolved under the parent / elite virtual union  
2. **Optional per-arm unique solves** — instances solved only when that arm is included (requires recording arm outcomes; Stage 1a already stores `arm_results` / `winning_arm_index` in instance stats for this)  
3. **Optional compact summary** — “arm0 unique=12, arm1 unique=3, unsolved=13” without dumping full paths if the prompt is too long  

Private metrics can keep full per-instance tables; only a bounded summary should reach the mutator.

## How this mirrors z3alpha without implementing greedy

| z3alpha Stage 1 | Stage 1b Shinka |
|-----------------|-----------------|
| Eval each linear strat alone | Virtual-union already does per-arm alone |
| Greedy pick by virtual union gain | LLM proposes next arm set using leftover hints |
| Deploy `(par-or …)` | Same deploy check: `evaluate.py --deploy-par-or` |

Stage 1b does **not** replace greedy with an optimal set cover; it only gives the mutator the signal greedy uses (what is still uncovered).

## Suggested payload (example)

```text
Parent solved 134/150 (virtual_union).
Unsolved (16): benchmark12.smt2, benchmark40.smt2, ...
Winning-arm histogram: {0: 90, 1: 30, 2: 14}
Arm unique solves (approx): arm0=88, arm1=22, arm2=10
Prefer keeping arms with unique coverage; add at most one new short arm aimed at leftovers.
```

Cap list length (e.g. first 20 unsolved names) to control tokens.

## Eval cost / engineering notes

- Virtual union already records `arm_results` when early-stop allows; unique-solve stats may need **no early-stop** on a diagnostic pass, or accept that early-stop undercounts later arms’ potential — document which definition you use  
- `MAX_PARALLEL_JOBS` should stay **1** until same-program re-eval variance is measured under 1b  
- Do not feed private full traces into the LLM  

## Failure modes

- Feedback too large → mutator ignores structure, copies names  
- Feedback only unsolved list → model adds arms that timeout on leftovers without dropping redundant arms  
- Treating deploy `par-or` scores as evolution fitness → confounds Stage 1a/1b comparison  

## Explicit non-goals for 1b

- OrElse, TryFor, probes, unequal timeouts (z3alpha Stage 2)  
- Meta-LLM experiment summarizer  
- Embedding / novelty rejection  
- Hard-coded greedy portfolio builder inside Shinka  

## Acceptance criteria (when implemented)

1. Same seed + Stage 1a controls, plus feedback wired and logged  
2. Ablation: 1a vs 1b on Leipzig 150, `jobs=1`, report mean±std over re-evals of best  
3. Qualitative: at least some accepted children that **retain** a prior unique-solving arm while adding another  
4. Docs in [`experiment_stages.md`](experiment_stages.md) updated to mark 1b implemented  
