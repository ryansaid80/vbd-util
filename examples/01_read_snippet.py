#!/usr/bin/env python3
"""
Read a snippet downloaded from the sensor's HTTP API and plot both channels.

    python examples/01_read_snippet.py [path/to/snippet.vbd]
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt

from vbd_util import read_all

path = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "data" / "snippet.vbd"
d = read_all(path)
print(d)

t_ms = (d.times() - d.times()[0]) * 1e3
fig, axes = plt.subplots(d.n_channels, 1, sharex=True, figsize=(8, 5))
for i, ax in enumerate(axes):
    ax.plot(t_ms, d.channel(i), lw=0.6)
    ax.set_ylabel(f"ch{i}")
axes[-1].set_xlabel(f"Time since {d.datetime:%Y-%m-%d %H:%M:%S.%f} UTC (ms)")
fig.tight_layout()
plt.show()
