---
title: "Search roadmap: exploiting the code-calculus searches we have not run, and the ones to build"
date: 2026-12-05
author: "@mathysrennela"
topics: [roadmap, code-calculus, frontier-search, presentation-search, sat, compositional]
---

A plan, written before running anything. Each item states what it searches, why it
might advance the board, and how we will know it did not work. Results go to
campaign records and submission notes, not here.

## Where we start

A single frontier-search run (code-calculus v0.3.3 development tree, seed 0, Haiku 5.5
as model) gave five candidates. One duplicated an existing board entry, one had a
parent that was an intermediate search state and could not be reproduced, and three
were submitted. Two lessons shape everything below:

1. **A candidate is only submittable if its parent is a board entry or a named
   family.** Every search must record the parent as `codes/<slug>.json` (or a
   base family) from the start, not reconstruct it afterwards. Searches that
   pass through intermediate states must persist the states.
2. **No matched-budget comparison of greedy and frontier search exists.** The
   claim that either is more efficient is unsupported. Every search below
   reports codes found per CPU-hour and per gate call, against the same board
   snapshot.

## Searches already implemented that we have not exploited

- **Compositional search** (multi-parent binary operations: A-PRODUCT, A-PUSHOUT,
  A-CONCAT, A-PULLBACK over pairs drawn from the board). Never run at scale.
  Plan: all pairs of board entries with n <= 40, each binary rule, then unary
  clean-up moves.
- **Presentation search** (row mixes and column moves that keep n, k, d and change
  only weight w and rank r). Cheap, and it can only improve w, so it targets
  weight-aware dominance: a lower-w presentation of an existing code
  can be board-advancing in a weight-split track even though n, k, d are
  unchanged. Run over every board entry, then submit only gate-passing,
  non-dominated results.
- **SAT-based local search.** Fix most of a code and let a solver choose the
  remaining checks to hit a target (k, d, w). Plan: neighbourhoods of the
  best codes per cell, not whole-code synthesis.
- **Greedy campaign with more than one parent.** Let greedy accept a second code
  as an operand for binary rules, so A-PRODUCT and A-PUSHOUT can appear in a greedy
  run. Compare with frontier search at equal budget.
- **Reachability pruning** to drop moves that cannot reach any open cell, before
  spending gate calls.

## New searches to build

1. **Presentation-aware board search.** Presentation search driven by the board:
   for each entry, search presentations that lower w and r, ranked by how many
   cells of the Pareto frontier they would dominate.
2. **Group-algebra enumeration near the best bivariate-bicycle codes.** Enumerate
   small neighbourhoods of the polynomial pairs behind current leaders instead of
   sampling the whole family.
3. **Pool and crossover search.** Keep a pool of board codes, recombine
   (pushout/gluing over shared qubit sets), with symmetry-aware deduplication so
   isomorphic offspring are not paid for twice.
4. **SAT large-neighbourhood search.** Item 3 of the list above, iterated: free a
   subset of qubits and checks, re-solve, accept on Pareto improvement.
5. **Surrogate-guided search.** Fit a cheap predictor of d (or of gate outcome)
   from code features and use it to rank candidates before the expensive gate.
   Only worthwhile if the predictor's rank correlation on held-out board codes is
   clearly above chance; we measure that first.

## Order and stopping rules

1. Presentation-aware board search (existing modules only).
2. Compositional pair sweep.
3. Multi-parent greedy vs frontier at matched budget.
4. Group-algebra enumeration, then SAT neighbourhoods, then pool/crossover.
5. Surrogate, last, because it is the only item that needs new data.

Each search stops after a fixed gate-call budget set before it starts, or after
three consecutive rounds with no board-advancing code, whichever comes first.

## What counts as a result

Only a code for which `verify/validate_candidate.py` returns `passed: true` and that
the gate labels board-advancing. A gain in d alone is re-measured against its peer at
matched depth before submission. Dominated codes are recorded as non-frontier
results and not submitted as frontier codes. Duplicates of existing entries are
dropped before a PR is opened, by checking the board for the same (n, k, d, w)
first.

## What the first runs showed (added 2026-12-05, same day)

Written after the first sweeps, so the plan above is no longer all prediction. Distances here are upper
bounds from witness searches; nothing in this section is a certified distance.

- **Compositional pair sweep.** Three seeds of the frontier search over pullback, pushout and gluing staged
  57 candidates. The gate marked all 57 board-advancing, but almost all are d = 2 in sparse, high-weight cells;
  only a handful have d of 3 or 4. None of the d >= 3 points has a board entry with the same n, k and weight and
  a lower d, so no d-only peer audit applies to them; a deeper re-measurement of each claim on fresh seeds is
  still pending.
- **Coset lifts with board protographs.** 40 classes were gated; every one passed at d = 2 and none was
  board-advancing. Only 12 board protograph patterns fit the column limit of the first run, and about 90 percent of
  sampled lifts were disconnected.
- **Check-addition search (the SAT-style item).** A counterexample-guided variant that adds light logicals as
  checks, first with a greedy hitting set and then with an exact one, staged nothing in three runs. We
  stopped it as unfruitful. No SAT solver was installed, so a real SAT formulation has not been tried.
- **Surrogate ranking.** A ridge model on cheap structural features ranks held-out board codes by d with
  Spearman 0.95, but that comes from size and k. Used to rank hypergraph-product offspring before the
  distance screen it was worse than chance: 1.3 percent of the top 30 percent by predicted d survived the
  board-dominance screen against 4.3 percent of the rest, and the rank correlation among survivors was
  -0.08. High predicted distance points at cells the board already dominates. Do not use it to pre-rank.
- **Pool and crossover.** Hypergraph products of check matrices from pairs of small board codes produced 22
  screen survivors, 18 staged; none has been through the gate yet.

Still open: the matched-budget comparison of greedy and frontier search, the gate pass over everything
staged, and the group-algebra neighbourhood search around the best bivariate-bicycle codes, whose screened
distances at low trial counts are too loose to trust before the gate.
