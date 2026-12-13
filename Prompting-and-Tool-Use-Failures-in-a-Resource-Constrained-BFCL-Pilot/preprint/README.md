# Preprint Artifacts & Minimal CPU Reproduction

This directory contains the reframed preprint artifacts for **Read-Only Blind Spots in Multi-Turn Tool-Use Evaluation: Evidence from a Hash-Frozen BFCL Pilot**, leaving the original coursework report in `../paper/` untouched.

## Contents

- `arxiv/`: Self-contained arXiv-ready LaTeX build (`main.tex`, `references.bib`, `figures/`).
- `workshop/`: Workshop-ready two-column LaTeX build (`main.tex`, `references.bib`, `figures/`) with a page-limit adjustment note.
- `repro_blind_spot.py`: Minimal CPU-only script reproducing the 4/4 `pwd()` evaluator blind-spot result without a GPU or model weights.
- `requirements-repro.txt`: Dependency and commit-pin notes for the CPU reproduction.

## Minimal CPU Reproduction (4/4 Blind-Spot Result)

No GPU, vLLM server, or model weights are required. Using Python >= 3.10 and `git`:

```bash
python repro_blind_spot.py --clone --output dispatch_repro.json
```

Or against an existing local checkout of `ShishirPatil/gorilla` at commit `6ea57973c7a6097fd7c5915698c54c17c5b1b6c8`:

```bash
python repro_blind_spot.py --bfcl-root /path/to/gorilla/berkeley-function-call-leaderboard --output dispatch_repro.json
```

Expected output:

```text
PASS: 6/6 reference passes; 4/4 injected pwd() accepted by _evaluate_single_multi_turn_entry; 4/4 rejected by multi_turn_irrelevance_checker.
```

The script verifies the SHA-256 hashes of `bfcl_eval/eval_checker/eval_runner.py` and the 10 locked BFCL checker/data files before executing.
