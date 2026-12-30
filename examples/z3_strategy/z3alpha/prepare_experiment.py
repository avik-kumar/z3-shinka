#!/usr/bin/env python3
"""Write a z3alpha experiment JSON with absolute train/log paths."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("template", type=Path, help="Experiment JSON template")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument(
        "--train-dir",
        type=Path,
        default=None,
        help="Override train_dir (default: Z3_SHINKA_TRAIN_BENCHMARK_DIR or run_config)",
    )
    parser.add_argument(
        "--parent-log-dir",
        type=Path,
        default=None,
        help="z3alpha parent_log_dir under .cache",
    )
    parser.add_argument("--z3path", type=str, default=None)
    args = parser.parse_args()

    shinka_root = Path(
        os.environ.get("Z3_SHINKA_ROOT", Path(__file__).resolve().parents[3])
    )
    train_dir = args.train_dir
    if train_dir is None:
        env_train = os.environ.get("Z3_SHINKA_TRAIN_BENCHMARK_DIR")
        if env_train:
            train_dir = Path(env_train)
        else:
            train_dir = shinka_root / "data" / "qfnia_dev" / "train" / "benchmarks"

    cfg = json.loads(args.template.read_text(encoding="utf-8"))
    cfg["train_dir"] = str(train_dir.resolve())
    if args.parent_log_dir is not None:
        cfg["parent_log_dir"] = str(args.parent_log_dir.resolve())
    elif "parent_log_dir" in cfg and cfg["parent_log_dir"]:
        cfg["parent_log_dir"] = str((shinka_root / cfg["parent_log_dir"]).resolve())
    if args.z3path:
        cfg["z3path"] = args.z3path
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()