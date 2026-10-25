#!/usr/bin/env python3
#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
"""
Generate the synthetic sample files in examples/data/.

The signals are made up (60 Hz hum, noise and a few decaying VLF bursts that
look roughly like lightning sferics), but the files use exactly the same
layouts a sensor produces:

    data/continuous.vbd  framed, 1 s in ten 100 ms records, like a sensor's
                         continuous recording file
    data/snippet.vbd     bare, one 150 ms record, like an HTTP API download
"""

from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from vbd_util import VBChannel, VBData, write_file

FS = 100_000
START = datetime(2025, 7, 11, 21, 50, 0, tzinfo=timezone.utc)
DURATION_S = 1.0
RECORD_S = 0.1
SFERICS_S = [0.12, 0.43, 0.71]   # burst times after START
SNIPPET_START_S = 0.40           # snippet covers 0.40-0.55 s, around the 2nd burst
SNIPPET_S = 0.15


def synth(n, fs, rng):
    """Two orthogonal channels: hum + noise + decaying bursts from a fixed bearing."""
    t = np.arange(n) / fs
    hum = 0.2 * np.sin(2 * np.pi * 60 * t)
    burst = np.zeros(n)
    for t0 in SFERICS_S:
        dt = t - t0
        on = dt >= 0
        burst[on] += np.exp(-dt[on] / 3e-4) * np.sin(2 * np.pi * 8e3 * dt[on])
    bearing = np.deg2rad(30)
    ch0 = np.cos(bearing) * burst + hum + 0.02 * rng.standard_normal(n)
    ch1 = np.sin(bearing) * burst + 0.5 * hum + 0.02 * rng.standard_normal(n)
    return ch0, ch1


def record(start_index, ch0, ch1):
    d = VBData(FS, start_index)
    d.add_channel(VBChannel(data=ch0))
    d.add_channel(VBChannel(data=ch1))
    return d


def main():
    out = Path(__file__).parent / "data"
    out.mkdir(exist_ok=True)

    rng = np.random.default_rng(0)
    n = int(DURATION_S * FS)
    ch0, ch1 = synth(n, FS, rng)
    start_index = int(START.timestamp()) * FS

    step = int(RECORD_S * FS)
    records = [record(start_index + i, ch0[i:i + step], ch1[i:i + step]) for i in range(0, n, step)]
    write_file(out / "continuous.vbd", records, framed=True)

    i0 = int(SNIPPET_START_S * FS)
    i1 = i0 + int(SNIPPET_S * FS)
    write_file(out / "snippet.vbd", record(start_index + i0, ch0[i0:i1], ch1[i0:i1]))

    for p in sorted(out.glob("*.vbd")):
        print(f"wrote {p} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
