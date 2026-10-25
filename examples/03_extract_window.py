#!/usr/bin/env python3
"""
Cut a time window out of a continuous file: the offline version of downloading
a snippet. Optionally save it as a bare snippet file.

    python examples/03_extract_window.py [file.vbd START_UTC DURATION_MS [out.vbd]]
    python examples/03_extract_window.py data/continuous.vbd 2025-07-11T21:50:00.700 50 window.vbd
"""

import sys
from datetime import datetime
from pathlib import Path

from vbd_util import read_window, write_file

if len(sys.argv) > 1:
    path = sys.argv[1]
    start = datetime.fromisoformat(sys.argv[2])
    duration_ms = float(sys.argv[3])
    out = sys.argv[4] if len(sys.argv) > 4 else None
else:
    path = Path(__file__).parent / "data" / "continuous.vbd"
    start = datetime.fromisoformat("2025-07-11T21:50:00.700")
    duration_ms = 50
    out = None

w = read_window(path, start, duration_ms / 1e3)   # naive datetimes are treated as UTC
print(w)
print(f"ch0 samples: {w.channel(0)[:5]} ...")

if out:
    write_file(out, w)
    print(f"saved {out}")
