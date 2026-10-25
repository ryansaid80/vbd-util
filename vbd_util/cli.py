#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
"""
Command line interface: print the records in a VBD file and plot a spectrogram.
"""

import argparse
from datetime import datetime, timezone

from .io import read_file
from .plotting import plot_spectrogram


def main(argv=None):
    """Main function for processing VBD files."""
    arg_parser = argparse.ArgumentParser(
        prog="vbd_util",
        description="Plot a spectrogram from the first N records of a VBD file.",
    )
    arg_parser.add_argument("-f", "--file", required=True, help="Path to VBD file")
    arg_parser.add_argument("-n", "--num-chunks", type=int, default=4, help="Number of initial records to concatenate")
    arg_parser.add_argument("-c", "--channel-index", type=int, default=0, help="Channel index for spectrogram")
    arg_parser.add_argument("--nperseg", type=int, default=1024, help="STFT window length")
    arg_parser.add_argument("--save-root", default="./", help="Output directory or filename prefix")
    arg_parser.add_argument("--no-log", action="store_true", help="Disable log(dB) scaling of spectrogram")
    arg_parser.add_argument("--vmin", type=float, default=-50, help="Color scale minimum (dB with log scaling)")
    arg_parser.add_argument("--vmax", type=float, default=10, help="Color scale maximum (dB with log scaling)")
    arg_parser.add_argument("--fmax-khz", type=float, default=10, help="Upper frequency limit of the plot in kHz")
    arg_parser.add_argument("--min-start-time", type=lambda s: datetime.strptime(s, '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc), help="Minimum start time, UTC (ISO format: YYYY-MM-DDTHH:MM:SS)")
    args = arg_parser.parse_args(argv)

    chunks = []
    for data in read_file(args.file):
        # optionally wait until start time greater than a supplied min time in args
        if args.min_start_time and data.datetime < args.min_start_time:
            continue

        chunks.append(data)
        print(data.to_string())
        if len(chunks) == args.num_chunks:
            break

    if len(chunks) < args.num_chunks:
        raise SystemExit(f"File ended before collecting {args.num_chunks} records (got {len(chunks)}).")

    plot_spectrogram(
        chunks,
        channel_index=args.channel_index,
        save_root=args.save_root,
        nperseg=args.nperseg,
        use_log=not args.no_log,
        cmap='jet',
        vmin=args.vmin,
        vmax=args.vmax,
        fmax_khz=args.fmax_khz,
    )
    print(f"Generated spectrogram (channel {args.channel_index}) from {args.num_chunks} records.")


if __name__ == '__main__':
    main()
