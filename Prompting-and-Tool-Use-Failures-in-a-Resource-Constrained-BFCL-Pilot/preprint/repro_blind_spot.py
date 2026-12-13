"""Minimal CPU-only reproduction of the BFCL multi-turn evaluator blind spot.

Demonstrates on pinned Gorilla BFCL commit 6ea57973c7a6097fd7c5915698c54c17c5b1b6c8 that:
1. `_evaluate_single_multi_turn_entry` imports `multi_turn_irrelevance_checker`
   but never invokes it, and `multi_turn_checker` skips state/response checks
   at empty-reference turns.
2. In all 4 intervention cases (families 2 and 3, miss_func and miss_param),
   injecting a read-only `pwd()` call at an empty-reference turn passes
   `_evaluate_single_multi_turn_entry` (4/4 pass) while being rejected by
   `multi_turn_irrelevance_checker` (4/4 fail).

Requires only Python >=3.10 standard library plus a local checkout of
ShishirPatil/gorilla at commit 6ea57973c7a6097fd7c5915698c54c17c5b1b6c8
(no GPU, no vLLM, no model weights).
"""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

PINNED_COMMIT = "6ea57973c7a6097fd7c5915698c54c17c5b1b6c8"
EVAL_RUNNER_REL = "bfcl_eval/eval_checker/eval_runner.py"
EVAL_RUNNER_SHA256 = (
    "b1033684908819ccb312d4d0e2c563359d69247412f00206013b2292b0e3ce81"
)
LOCKED_FILES = {
    "bfcl_eval/constants/executable_backend_config.py": "1214b960de5d86840e379007c70bc9570203e0b5a926ea740ff00c605a531e57",
    "bfcl_eval/eval_checker/multi_turn_eval/multi_turn_checker.py": "b3b787515eda3bf0e365e39634a8fc7f831763f010f716d35d86f96fd5aab1b5",
    "bfcl_eval/eval_checker/multi_turn_eval/multi_turn_utils.py": "9fdbd779ec715959c310445b54b431e91abaa8b45a302abb6fd8db8d61b62ba2",
    "bfcl_eval/eval_checker/multi_turn_eval/func_source_code/gorilla_file_system.py": "84173750930b09aaa31b90547c9bd79ce75714682608b35e78a9c1ea259faf2b",
    "bfcl_eval/data/BFCL_v4_multi_turn_base.json": "1a21a995d06fd6f20ba55de7bced30ef953ec35e998f502ec2ecf4d66ef1c43a",
    "bfcl_eval/data/possible_answer/BFCL_v4_multi_turn_base.json": "1fee67823b317571649177dd89d63969feaae4e810cc7448ee55ba797fb7c8fc",
    "bfcl_eval/data/BFCL_v4_multi_turn_miss_func.json": "87d28ce10e37d864b72de85d5732eef2a867b241d6c1c99b4ae682c9e3ea921c",
    "bfcl_eval/data/possible_answer/BFCL_v4_multi_turn_miss_func.json": "69e679b806d1c871b05393a4b95583bb973248e5b8d96c2d7f4ca05e29fc32e6",
    "bfcl_eval/data/BFCL_v4_multi_turn_miss_param.json": "f0c66dda3795f5f53e3e1c0cc8ba0246b6761c8f58bdba8317203bf451ab8838",
    "bfcl_eval/data/possible_answer/BFCL_v4_multi_turn_miss_param.json": "59c442901779e2c31c33abcd566d032e03736e5ad8069de2fe05489873046ecf",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clone_pinned_bfcl(dest: Path) -> Path:
    repo_dir = dest / "gorilla"
    subprocess.run(
        [
            "git",
            "clone",
            "-c",
            "core.autocrlf=false",
            "--filter=blob:none",
            "--no-checkout",
            "https://github.com/ShishirPatil/gorilla.git",
            str(repo_dir),
        ],
        check=True,
    )
    subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-C", str(repo_dir), "checkout", PINNED_COMMIT],
        check=True,
    )
    return repo_dir / "berkeley-function-call-leaderboard"


def verify_pins(bfcl_root: Path) -> Path:
    runner_path = bfcl_root / EVAL_RUNNER_REL
    actual_runner = sha256_file(runner_path)
    if actual_runner != EVAL_RUNNER_SHA256:
        raise AssertionError(
            f"eval_runner.py SHA-256 mismatch: {actual_runner} != {EVAL_RUNNER_SHA256}"
        )
    for rel, expected in LOCKED_FILES.items():
        actual = sha256_file(bfcl_root / rel)
        if actual != expected:
            raise AssertionError(f"{rel} SHA-256 mismatch: {actual} != {expected}")
    return runner_path


def extract_evaluator(runner_path: Path, bfcl_root: Path):
    sys.path.insert(0, str(bfcl_root))
    from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import (
        multi_turn_checker,
        multi_turn_irrelevance_checker,
    )
    from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import (
        is_empty_execute_response,
    )

    tree = ast.parse(runner_path.read_text(encoding="utf-8"))
    node = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef)
        and n.name == "_evaluate_single_multi_turn_entry"
    )
    namespace = {
        "BaseHandler": object,
        "multi_turn_checker": multi_turn_checker,
        "is_empty_execute_response": is_empty_execute_response,
    }
    exec(
        compile(ast.Module(body=[node], type_ignores=[]), str(runner_path), "exec"),
        namespace,
    )
    return namespace[node.name], multi_turn_irrelevance_checker


class IdentityDecoder:
    def decode_execute(self, step, **kwargs):
        assert isinstance(step, list) and all(isinstance(s, str) for s in step)
        return step


def load_jsonl(path: Path) -> dict:
    return {
        r["id"]: r
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
        for r in [json.loads(line)]
    }


def run_repro(bfcl_root: Path, output_path: Path | None = None) -> dict:
    runner_path = verify_pins(bfcl_root)
    evaluate, irrelevance_checker = extract_evaluator(runner_path, bfcl_root)

    rows = []
    ref_passes = 0
    dispatch_accepted = 0
    irrelevance_rejected = 0
    prefix = "repro_" + uuid.uuid4().hex

    for category in ("base", "miss_func", "miss_param"):
        data_path = bfcl_root / "bfcl_eval/data" / f"BFCL_v4_multi_turn_{category}.json"
        ans_path = data_path.parent / "possible_answer" / data_path.name
        entries = load_jsonl(data_path)
        answers = load_jsonl(ans_path)
        for family in (2, 3):
            key = f"multi_turn_{category}_{family}"
            entry = entries[key]
            gold = answers[key]["ground_truth"]
            raw = [[list(calls)] for calls in gold]

            baseline = evaluate(
                IdentityDecoder(),
                key,
                raw,
                gold,
                copy.deepcopy(entry),
                prefix + "_ref",
                "multi_turn_" + category,
            )
            assert baseline["valid"], f"Baseline reference failed for {key}"
            ref_passes += 1

            empty_turns = [i for i, calls in enumerate(gold) if not calls]
            row = {
                "case_id": key,
                "reference_dispatch_valid": True,
                "corruption": None,
            }
            if empty_turns:
                turn_idx = empty_turns[0]
                corrupted = copy.deepcopy(raw)
                corrupted[turn_idx] = [["pwd()"]]
                wrapper = evaluate(
                    IdentityDecoder(),
                    key,
                    corrupted,
                    gold,
                    copy.deepcopy(entry),
                    prefix + "_pwd",
                    "multi_turn_" + category,
                )
                direct = irrelevance_checker(corrupted, gold)
                assert wrapper["valid"] and not direct["valid"]
                dispatch_accepted += 1
                irrelevance_rejected += 1
                row["corruption"] = {
                    "turn": turn_idx,
                    "injected_call": "pwd()",
                    "official_dispatch_valid": wrapper["valid"],
                    "direct_irrelevance_valid": direct["valid"],
                }
            rows.append(row)

    result = {
        "upstream_commit": PINNED_COMMIT,
        "eval_runner_sha256": EVAL_RUNNER_SHA256,
        "reference_dispatch_passes": ref_passes,
        "injected_pwd_accepted_by_dispatch": dispatch_accepted,
        "injected_pwd_rejected_by_irrelevance_checker": irrelevance_rejected,
        "cases": rows,
    }
    if output_path is not None:
        output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"PASS: {ref_passes}/6 reference passes; "
        f"{dispatch_accepted}/4 injected pwd() accepted by _evaluate_single_multi_turn_entry; "
        f"{irrelevance_rejected}/4 rejected by multi_turn_irrelevance_checker."
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bfcl-root",
        type=Path,
        help="Path to gorilla/berkeley-function-call-leaderboard at commit 6ea57973c7a6097fd7c5915698c54c17c5b1b6c8",
    )
    parser.add_argument(
        "--clone",
        action="store_true",
        help="Clone ShishirPatil/gorilla at the pinned commit into a temporary directory",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional JSON output path",
    )
    args = parser.parse_args()

    if args.bfcl_root is not None:
        run_repro(args.bfcl_root.resolve(), args.output)
    elif args.clone:
        with tempfile.TemporaryDirectory() as td:
            bfcl_root = clone_pinned_bfcl(Path(td))
            run_repro(bfcl_root, args.output)
    else:
        parser.error("Provide either --bfcl-root PATH or --clone")


if __name__ == "__main__":
    main()
