#!/usr/bin/env python3
"""Install data/qf_nia_dev train/test layout from a Leipzig source tree.

Primary source: frozen qf_nia_leipzig_150 manifest (train/, train2/, test/ relpaths).
Fallback for dev smoke: FastSMT leipzig tree (train/ + test/ only).
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

from result_schema import sha256_benchmark_dir

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = _REPO_ROOT / "data" / "qf_nia_dev"


def _copy_flat(src_dir: Path, dst_dir: Path) -> list[dict]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for smt in sorted(src_dir.rglob("*.smt2")):
        dest = dst_dir / smt.name
        if dest.exists():
            raise SystemExit(f"Duplicate basename across splits: {smt.name}")
        shutil.copy2(smt, dest)
        rows.append(
            {
                "instance_id": smt.stem,
                "basename": smt.name,
                "source_relpath": str(smt),
            }
        )
    return rows


def install_from_frozen_manifest(manifest_path: Path, dataset_root: Path) -> None:
    manifest_path = manifest_path.resolve()
    base = manifest_path.parent
    train_rows: list[dict] = []
    test_rows: list[dict] = []
    with manifest_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            relpath = row.get("path") or row.get("source_relpath") or ""
            split = row.get("split")
            if not split:
                if "/train2/" in relpath or relpath.startswith("train2/"):
                    split = "train"
                elif "/train/" in relpath or relpath.startswith("train/"):
                    split = "train"
                elif "/test/" in relpath or relpath.startswith("test/"):
                    split = "test"
            src = (base / relpath).resolve()
            if not src.is_file():
                raise SystemExit(f"Missing instance from manifest: {src}")
            basename = src.name
            bucket = row.get("bucket", "")
            record = {
                "instance_id": row.get("instance_id") or src.stem,
                "split": split,
                "bucket": bucket,
                "basename": basename,
                "source_relpath": relpath,
            }
            if split == "test":
                test_rows.append((basename, src, record))
            elif split == "train":
                train_rows.append((basename, src, record))
            else:
                raise SystemExit(f"Unknown split for {relpath}: {split}")

    train_dst = dataset_root / "train" / "benchmarks"
    test_dst = dataset_root / "test" / "benchmarks"
    if train_dst.exists():
        shutil.rmtree(train_dst.parent)
    manifest_records = []
    for basename, src, record in train_rows:
        train_dst.mkdir(parents=True, exist_ok=True)
        dest = train_dst / basename
        if dest.exists():
            raise SystemExit(f"Duplicate train basename: {basename}")
        shutil.copy2(src, dest)
        manifest_records.append(record)
    for basename, src, record in test_rows:
        test_dst.mkdir(parents=True, exist_ok=True)
        dest = test_dst / basename
        if dest.exists():
            raise SystemExit(f"Duplicate test basename: {basename}")
        shutil.copy2(src, dest)
        manifest_records.append(record)

    train_hash = sha256_benchmark_dir(train_dst)
    test_hash = sha256_benchmark_dir(test_dst)
    _write_outputs(dataset_root, manifest_records, train_hash, test_hash, len(train_rows), len(test_rows))


def install_from_fastsmt_leipzig(leipzig_root: Path, dataset_root: Path) -> None:
    leipzig_root = leipzig_root.resolve()
    train_src = leipzig_root / "train"
    test_src = leipzig_root / "test"
    if not train_src.is_dir() or not test_src.is_dir():
        raise SystemExit(f"Expected train/ and test/ under {leipzig_root}")
    train_dst = dataset_root / "train" / "benchmarks"
    test_dst = dataset_root / "test" / "benchmarks"
    if dataset_root.exists():
        shutil.rmtree(dataset_root)
    train_records = [
        {**r, "split": "train", "bucket": "fastsmt_leipzig"}
        for r in _copy_flat(train_src, train_dst)
    ]
    test_records = [
        {**r, "split": "test", "bucket": "fastsmt_leipzig"}
        for r in _copy_flat(test_src, test_dst)
    ]
    manifest_records = train_records + test_records
    train_hash = sha256_benchmark_dir(train_dst)
    test_hash = sha256_benchmark_dir(test_dst)
    _write_outputs(
        dataset_root,
        manifest_records,
        train_hash,
        test_hash,
        len(train_records),
        len(test_records),
        note="Installed from FastSMT leipzig; counts may differ from frozen Leipzig 150 (89/61).",
    )


def _write_outputs(
    dataset_root: Path,
    manifest_records: list[dict],
    train_hash: str,
    test_hash: str,
    train_count: int,
    test_count: int,
    note: str = "",
) -> None:
    dataset_root.mkdir(parents=True, exist_ok=True)
    manifest_path = dataset_root / "manifest.csv"
    fieldnames = ["instance_id", "split", "bucket", "basename", "source_relpath"]
    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in manifest_records:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    summary = {
        "train_count": train_count,
        "test_count": test_count,
        "train_hash": train_hash,
        "test_hash": test_hash,
        "screening_note": note,
    }
    (dataset_root / "split_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Install qf_nia_dev dataset layout.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument(
        "--frozen-manifest",
        type=Path,
        help="Path to qf_nia_leipzig_150/manifest.csv",
    )
    src.add_argument(
        "--fastsmt-leipzig",
        type=Path,
        help="Path to fastsmt_benchmarks/qf_nia/leipzig",
    )
    args = parser.parse_args()
    if args.frozen_manifest:
        install_from_frozen_manifest(args.frozen_manifest, args.out)
    else:
        install_from_fastsmt_leipzig(args.fastsmt_leipzig, args.out)


if __name__ == "__main__":
    main()