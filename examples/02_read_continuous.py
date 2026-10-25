#!/usr/bin/env python3
"""
Walk through a sensor's continuous recording file one record at a time.

Continuous files can be hundreds of MB, so iterate with read_file rather than
loading everything with read_all.

    python examples/02_read_continuous.py [path/to/processed.2025-07-11T21-50-00.vbd]
"""

import sys
from pathlib import Path

import numpy as np

from vbd_util import read_file

path = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "data" / "continuous.vbd"

for i, d in enumerate(read_file(path)):
    duration_ms = 1e3 * d.n_samples / d.sample_frequency
    peaks = ", ".join(f"{np.max(np.abs(d.channel(c))):.3f}" for c in range(d.n_channels))
    print(f"record {i:4d}  {d.datetime:%H:%M:%S.%f}  {duration_ms:7.1f} ms  peak |x| per channel: {peaks}")
