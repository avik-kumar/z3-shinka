# Paper plan

Status: planning document. This records the comparison Avik specified for the paper. It is not an implementation.

## Claim

The novel contribution is hybrid Monte Carlo search: LLM-guided PUCT for Z3 strategy synthesis. That method is the proposed approach. It is not a baseline.

The comparison is LLM-guided PUCT against three baselines, on the same frozen Leipzig 150 set, with standardized repeats and budgets.

## Baselines

All three baselines are run so their outputs are comparable and reported in the same form as the proposed method.

1. **Raw ShinkaEvolve, variant 1A.** LLM evolutionary search with no prior context of solved strategies or solved instances. In the current ladder this is Stage 1a: virtual-union fitness over a list of Then-arms, seed `[["simplify", "smt"]]`, no leftover-instance feedback.
2. **Raw ShinkaEvolve, variant 1B.** The same ShinkaEvolve search, plus prior context of solved instances. In the current ladder this is Stage 1b: the mutator is shown which instances are already solved or still unsolved, and optionally which arm uniquely solved them.
3. **Plain Monte Carlo search.** UCT from the Z3 Alpha repository, with no LLM prior.

October OrElse scores stay out of the main comparison. That run used sequential OrElse with equal TryFor slices, which is a different scoring rule from virtual union.

## Dataset

The frozen Leipzig 150 set was saved off this cloud machine. It can also be recreated with the existing sampler script. Final paper runs use one frozen 150-instance set. Rescreening on another machine can move instances across easy, medium, and hard buckets if timings differ, so a rebuild is for audit and recovery, and the paper table uses the frozen copy.

Expected mix: 90 easy, 30 medium, 30 hard. Per-instance timeout for the comparison: 10 seconds.

## What every method reports

Put every method in one table, including the proposed method and the three baselines. Columns:

- solved count
- PAR10
- budget used
- wall time
- LLM calls, where the method uses an LLM
- mean and spread across repeats

Also report a plot of instances solved against search budget. That plot is the efficiency claim: hybrid LLM plus UCT should be more efficient than only the LLM and only MCTS.

Add a short note on whether the resulting portfolios are complementary.

## Repeats and budgets

Repeats and budgets are standardized across all runs. Match budget across methods by a shared unit, either solver evaluations or wall-clock time, because MCTS counts simulations and ShinkaEvolve counts generations. Repeat each method the same number of times.

Before trusting the table, re-score one fixed strategy several times on an idle machine with sequential evaluation, and record solve count and per-instance times. Variation only near the 10 second timeout is acceptable. A large swing for the same strategy, such as 3 seconds then 6 seconds then 10 seconds, is a stability problem.

## Machines

Development, coding, and script writing happen off the Ha Lab PC. The Ha Lab PC is Ubuntu. Final runs there only pull the prepared code and execute the prepared commands. Results are copied off that machine.

## Open details for the table

These still need a number or a rule before the paper runs:

- repeat count
- whether the shared budget unit is solver evaluations or wall-clock time
- the exact budget value
- whether plain UCT and LLM-guided PUCT deploy a stage-1 `(par-or ...)` portfolio or a single linear strategy
