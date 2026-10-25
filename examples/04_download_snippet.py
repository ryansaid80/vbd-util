#!/usr/bin/env python3
"""
Download a snippet from a sensor's HTTP API and read it.

    pip install requests
    python examples/04_download_snippet.py --host <sensor-host> --start 2025-07-11T21:50:00.400 --duration-ms 150

Needs network access to a sensor; the host and port below are placeholders.
"""

import argparse
from datetime import datetime

import requests

from vbd_util import read_all

parser = argparse.ArgumentParser()
parser.add_argument("--host", required=True, help="Sensor host name or IP")
parser.add_argument("--port", type=int, default=8888)
parser.add_argument("--prefix", choices=["processed", "raw"], default="processed",
                    help="Signal stage: after (processed) or before (raw) the sensor's filters")
parser.add_argument("--start", required=True, help="Start time, UTC, ISO format")
parser.add_argument("--duration-ms", type=int, default=150)
parser.add_argument("--out", default="snippet.vbd")
args = parser.parse_args()

start = datetime.fromisoformat(args.start)
response = requests.get(
    f"http://{args.host}:{args.port}/data/continuous/time/binary",
    params={
        "prefix": args.prefix,
        "startTime": start.strftime("%Y%m%dT%H%M%S.%f")[:-3] + "Z",
        "durationMillis": args.duration_ms,
    },
    timeout=30,
)
response.raise_for_status()     # HTTP 400: request too long; fetch it in pieces

if not response.content:
    raise SystemExit("Sensor has no data for that time range (empty response).")

with open(args.out, "wb") as fh:
    fh.write(response.content)

d = read_all(args.out)
print(f"saved {args.out}")
print(d)
