#!/usr/bin/env python3
"""Leipzig 150 stratified sampler (evaluation / audit only).

Phase 0 dev install uses the frozen bundle ``data/qf_nia_leipzig_150`` and
``install_qfnia_dev.py`` → ``data/qfnia_dev``. Do not download the full FastSMT
corpus on cloud dev VMs (evaluation PC only).

``DEFAULT_DATASET`` points at legacy z3alpha custom layout when rebuilding from
a saved checkout next to this repo: ``../z3alpha/data/custom/qf_nia_leipzig_150``.
"""

from __future__ import annotations

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_DATASET = (
    _REPO_ROOT.parent / "z3alpha" / "data" / "custom" / "qf_nia_leipzig_150"
)

EXPECTED_TRAIN = 89
EXPECTED_TEST = 61
EXPECTED_TOTAL = 150
