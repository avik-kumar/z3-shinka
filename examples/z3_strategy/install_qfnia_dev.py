#!/usr/bin/env python3
"""Install ``data/qfnia_dev`` flat train/test layout from frozen ``qf_nia_leipzig_150``.

Reads ``data/qf_nia_leipzig_150/manifest.csv`` (paths under ``train/``,
``train2/`` → train split; ``test/`` → test). Writes flat ``train/benchmarks``
and ``test/benchmarks``, new manifest with per-file sha256, and ``split_summary.json``.

Validates 89 train + 61 test = 150 and disjoint basenames. Optional
``--remove-source`` deletes the legacy ``qf_nia_leipzig_150`` tree after success.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

from result_schema import sha256_benchmark_dir

_REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE_ROOT = _REPO_ROOT / "data" / "qf_nia_leipzig_150"
DEFAULT_FROZEN_MANIFEST = DEFAULT_SOURCE_ROOT / "manifest.csv"
DEFAULT_OUT = _REPO_ROOT / "data" / "qfnia_dev"

EXPECTED_TRAIN = 89
EXPECTED_TEST = 61
EXPECTED_TOTAL = 150

MANIFEST_FIELDS = ("instance_id", "split", "bucket", "sha256", "source_relpath")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _infer_split(relpath: str, row_split: str | None) -> str:
    if row_split in ("train", "test"):
        return row_split
    rel = relpath.replace("\\", "/").lstrip("/")
    if rel.startswith("test/") or "/test/" in f"/{rel}":
        return "test"
    if rel.startswith("train2/") or "/train2/" in f"/{rel}":
        return "train"
    if rel.startswith("train/") or "/train/" in f"/{rel}":
        return "train"
    raise ValueError(f"Cannot infer split for {relpath!r}")


def install_from_frozen_manifest(manifest_path: Path, dataset_root: Path) -> dict:
    manifest_path = manifest_path.resolve()
    base = manifest_path.parent
    train_items: list[tuple[Path, dict]] = []
    test_items: list[tuple[Path, dict]] = []

    with manifest_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("manifest.csv has no header")
        for row in reader:
            relpath = (row.get("source_relpath") or row.get("path") or "").strip()
            if not relpath:
                raise ValueError(f"Row missing path: {row}")
            split = _infer_split(relpath, (row.get("split") or "").strip() or None)
            src = (base / relpath).resolve()
            if not src.is_file():
                raise FileNotFoundError(f"Missing instance from manifest: {src}")
            record = {
                "instance_id": (row.get("instance_id") or src.stem).strip(),
                "split": split,
                "bucket": (row.get("bucket") or "").strip(),
                "source_relpath": relpath.replace("\\", "/"),
            }
            if split == "test":
                test_items.append((src, record))
            else:
                train_items.append((src, record))

    if dataset_root.exists():
        shutil.rmtree(dataset_root)
    train_dst = dataset_root / "train" / "benchmarks"
    test_dst = dataset_root / "test" / "benchmarks"
    train_dst.mkdir(parents=True)
    test_dst.mkdir(parents=True)

    manifest_records: list[dict[str, str]] = []
    seen_basenames: set[str] = set()

    def _install_split(items: list[tuple[Path, dict]], dest_dir: Path) -> None:
        for src, record in items:
            basename = src.name
            if basename in seen_basenames:
                raise ValueError(f"Duplicate basename across splits: {basename}")
            seen_basenames.add(basename)
            dest = dest_dir / basename
            shutil.copy2(src, dest)
            manifest_records.append(
                {
                    **record,
                    "sha256": _sha256_file(dest),
                }
            )

    _install_split(train_items, train_dst)
    _install_split(test_items, test_dst)

    train_count = len(train_items)
    test_count = len(test_items)
    if train_count != EXPECTED_TRAIN or test_count != EXPECTED_TEST:
        raise ValueError(
            f"Expected {EXPECTED_TRAIN} train + {EXPECTED_TEST} test = {EXPECTED_TOTAL}; "
            f"got train={train_count}, test={test_count}"
        )

    train_hash = sha256_benchmark_dir(train_dst)
    test_hash = sha256_benchmark_dir(test_dst)

    dataset_root.mkdir(parents=True, exist_ok=True)
    with (dataset_root / "manifest.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for row in manifest_records:
            writer.writerow({k: row[k] for k in MANIFEST_FIELDS})

    summary = {
        "train_count": train_count,
        "test_count": test_count,
        "total_count": train_count + test_count,
        "train_hash": train_hash,
        "test_hash": test_hash,
        "screening_note": (
            "Partition from qf_nia_leipzig_150 manifest (train/ + train2/ → train, "
            "test/ → test); no re-randomization."
        ),
    }
    (dataset_root / "split_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--frozen-manifest",
        type=Path,
        default=DEFAULT_FROZEN_MANIFEST,
        help="Path to qf_nia_leipzig_150/manifest.csv",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--remove-source",
        action="store_true",
        help="Delete data/qf_nia_leipzig_150 after a successful install",
    )
    args = parser.parse_args(argv)

    manifest_path = args.frozen_manifest.resolve()
    if not manifest_path.is_file():
        print(
            f"Frozen manifest not found: {manifest_path}\n"
            "Place the Leipzig 150 bundle at data/qf_nia_leipzig_150/ "
            "(train/, train2/, test/ + manifest.csv) or pass --frozen-manifest.",
            file=sys.stderr,
        )
        return 1

    try:
        summary = install_from_frozen_manifest(manifest_path, args.out.resolve())
    except (OSError, ValueError) as exc:
        print(f"install failed: {exc}", file=sys.stderr)
        return 1

    if args.remove_source:
        source_root = manifest_path.parent
        shutil.rmtree(source_root)
        print(f"Removed source tree: {source_root}")

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())