#!/usr/bin/env python3
#
# Copyright (c) Vaisala Oyj. All rights reserved.
#
"""
Main script for processing VBD (Vaisala Broadband Data) files.
"""
#!/usr/bin/env python3
import argparse
from vbd_util.io import read_file
from vbd_util.plotting import plot_spectrogram
from datetime import datetime, timezone




def main():
    """Main function for processing VBD files."""
    arg_parser = argparse.ArgumentParser()
    arg_parser.add_argument("-f", "--file", required=True, help="Path to VBD file")
    arg_parser.add_argument("-n", "--num-chunks", type=int, default=4, help="Number of initial chunks to concatenate")
    arg_parser.add_argument("-c", "--channel-index", type=int, default=0, help="Channel index for spectrogram")
    arg_parser.add_argument("--nperseg", type=int, default=1024, help="STFT window length")
    arg_parser.add_argument("--save-root", default="./", help="Output directory or filename prefix")
    arg_parser.add_argument("--no-log", action="store_true", help="Disable log(dB) scaling of spectrogram")
    arg_parser.add_argument("--min-start-time", type=lambda s: datetime.strptime(s, '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc), help="Minimum start time (ISO format: YYYY-MM-DDTHH:MM:SS)")
    args = arg_parser.parse_args()

    chunks = []
    for data in read_file(args.file):

        start_time = data.datetime 
        # optionally wait until start time greater than a supplied min time in args
        if args.min_start_time and start_time < args.min_start_time:
            continue


        if len(chunks) < args.num_chunks:
            chunks.append(data)
            print(data.to_string())
            if len(chunks) == args.num_chunks:
                plot_spectrogram(
                    chunks,
                    channel_index=args.channel_index,
                    save_root=args.save_root,
                    nperseg=args.nperseg,
                    use_log=not args.no_log,
                    cmap='jet',
                    vmin=-50,
                    vmax=10
                )
                print(f"Generated spectrogram (channel {args.channel_index}) from {args.num_chunks} chunks.")
                break

    if len(chunks) < args.num_chunks:
        raise ValueError(f"File ended before collecting {args.num_chunks} chunks (got {len(chunks)}).")


if __name__ == '__main__':
    main()