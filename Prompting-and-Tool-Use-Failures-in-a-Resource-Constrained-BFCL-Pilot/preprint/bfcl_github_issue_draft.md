# Draft GitHub Issue for `ShishirPatil/gorilla` (DO NOT POST AUTOMATICALLY)

**Title:** `[BFCL] Multi-turn evaluator imports multi_turn_irrelevance_checker but never invokes it in _evaluate_single_multi_turn_entry`

**Body:**

### Summary
In `bfcl_eval/eval_checker/eval_runner.py` (inspected at commit `6ea57973c7a6097fd7c5915698c54c17c5b1b6c8`), `multi_turn_irrelevance_checker` is imported at the module level, but `_evaluate_single_multi_turn_entry` only calls `multi_turn_checker` and returns its result. Because `multi_turn_checker` skips state and execution-response comparison on turns where the ground-truth call list is empty, non-mutating / read-only tool calls (such as `pwd()`) emitted during abstention/missing-info turns pass `_evaluate_single_multi_turn_entry` even though `multi_turn_irrelevance_checker` rejects them.

### Minimal CPU-Only Reproduction
We verified this behavior on CPU without a GPU or model weights using an AST-extracted `_evaluate_single_multi_turn_entry` and an identity decoder on BFCL v4 multi-turn tasks (Families 2 and 3 across `base`, `miss_func`, and `miss_param`):

1. All 6 author-reference trajectories pass `_evaluate_single_multi_turn_entry`.
2. Injecting a single read-only `pwd()` call at the first empty-reference turn in each of the 4 intervention cases:
   - `multi_turn_miss_func_2` (Turn 3)
   - `multi_turn_miss_func_3` (Turn 0)
   - `multi_turn_miss_param_2` (Turn 0)
   - `multi_turn_miss_param_3` (Turn 1)
   results in **4/4 passing** `_evaluate_single_multi_turn_entry`, while calling `multi_turn_irrelevance_checker` directly **rejects 4/4**.

A standalone CPU-only reproduction script (`repro_blind_spot.py`) is available at:
`https://github.com/Omkar-Mohije/awesome-tool-selection-agentic-ai/blob/main/Prompting-and-Tool-Use-Failures-in-a-Resource-Constrained-BFCL-Pilot/preprint/repro_blind_spot.py`

Run:
```bash
python repro_blind_spot.py --clone --output dispatch_repro.json
```

### Suggested Fix / Discussion
- Invoke `multi_turn_irrelevance_checker` inside `_evaluate_single_multi_turn_entry` (or inside `multi_turn_checker` for empty-reference turns) if strict no-call abstention is intended on `miss_func` / `miss_param` turns; or
- Explicitly document whether read-only inspection calls (e.g., `pwd()`, `ls()`) are permitted on empty-reference turns so benchmark users can interpret multi-turn scores consistently.
