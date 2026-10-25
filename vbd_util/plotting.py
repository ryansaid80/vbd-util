#
# Copyright (c) 2025 Vaisala
# SPDX-License-Identifier: MIT
#
"""
Plotting functions for VBD (Vaisala Broadband Data) visualization.
"""

import os

import numpy as np
import matplotlib.pyplot as plt
from .models import VBData
from typing import List, Sequence, Optional
try:
    from scipy.signal import spectrogram
except ImportError:
    spectrogram = None


def _assert_compatible(chunks: Sequence[VBData]):
    if len(chunks) == 0:
        raise ValueError("No VBData chunks provided.")
    sf0 = chunks[0].sample_frequency
    n_ch0 = len(chunks[0].channels)
    for i, d in enumerate(chunks):
        if d.sample_frequency != sf0:
            raise ValueError(f"Sample frequency mismatch at chunk {i}: {d.sample_frequency} != {sf0}")
        if len(d.channels) != n_ch0:
            raise ValueError(f"Channel count mismatch at chunk {i}: {len(d.channels)} != {n_ch0}")


def concatenate_channel(chunks: Sequence[VBData], channel_index: int):
    """
    Concatenate a single channel across sequential VBData chunks.

    Args:
        chunks: Sequence of VBData objects (time-contiguous).
        channel_index: Channel to extract.

    Returns:
        np.ndarray of concatenated samples (1D), sample_frequency (float).
    """
    _assert_compatible(chunks)
    data = np.concatenate([c.channels[channel_index].data for c in chunks])
    return data, chunks[0].sample_frequency


def concatenate_all_channels(chunks: Sequence[VBData]):
    """
    Concatenate all channels across sequential VBData chunks.

    Returns:
        list[np.ndarray], sample_frequency
    """
    _assert_compatible(chunks)
    n_ch = len(chunks[0].channels)
    concatenated = [
        np.concatenate([c.channels[i].data for c in chunks]) for i in range(n_ch)
    ]
    return concatenated, chunks[0].sample_frequency


def plot_spectrogram(
    chunks: Sequence[VBData],
    channel_index: int,
    save_root: str,
    nperseg: int = 1024,
    noverlap: Optional[int] = None,
    detrend: str = "constant",
    scaling: str = "density",
    cmap: str = "viridis",
    vmin: Optional[float] = None,
    vmax: Optional[float] = None,
    use_log: bool = True,
    fmax_khz: Optional[float] = None,
    ):
    """
    Concatenate sequential VBData chunks for one channel and plot a spectrogram.

    Notes:
        - If vmin or vmax is None they are auto-derived from the 1st / 99th percentiles.
        - The first chunk's datetime attribute is used to annotate the x-axis
          (as "Time since <timestamp> (s)") and embedded into the output filename.

    Args:
        chunks: Sequential VBData objects.
        channel_index: Channel to visualize.
        save_root: Output directory prefix (path + optional prefix).
        nperseg: Window length for STFT.
        noverlap: Overlap; defaults to nperseg//2 if None.
        detrend: Detrend method passed to scipy.signal.spectrogram.
        scaling: 'density' or 'spectrum'.
        cmap: Matplotlib colormap.
        vmin, vmax: Color limits (after log if use_log). If either is None it will
            be auto-estimated from the 1st and 99th percentiles (independently).
        use_log: If True, convert power to dB.
        fmax_khz: Upper limit of the frequency axis in kHz; None shows up to Nyquist.
    Returns:
        (f, t, S) frequency bins, time bins, (possibly dB) spectrogram matrix.
    """
    if spectrogram is None:
        raise ImportError("scipy is required for plot_spectrogram. Install with: pip install scipy")

    x, fs = concatenate_channel(chunks, channel_index)
    if noverlap is None:
        noverlap = nperseg // 2

    f, t, Sxx = spectrogram(
        x,
        fs=fs,
        nperseg=nperseg,
        noverlap=noverlap,
        detrend=detrend,
        scaling=scaling,
        mode="psd",
    )
    if use_log:
        S_plot = 10.0 * np.log10(Sxx + 1e-15)
        label = "Power (dB)"
    else:
        S_plot = Sxx
        label = "Power"

    # Auto-determine vmin/vmax if not supplied (robust percentiles)
    if vmin is None or vmax is None:
        finite = np.isfinite(S_plot)
        if finite.any():
            data = S_plot[finite]
            if vmin is None:
                vmin = np.percentile(data, 1)
            if vmax is None:
                vmax = np.percentile(data, 99)
            if vmin >= vmax:  # Fallback if degenerate
                vmin, vmax = data.min(), data.max()

    # start time in datetime
    start_time = chunks[0].datetime
   
    # Stringify and sanitize for filename if present
    start_label = None
    if start_time is not None:
        start_label = str(start_time)
        safe_start = start_label.replace(":", "").replace(" ", "_").replace("/", "-")
    else:
        safe_start = "start_unknown"

    plt.figure(figsize=(8, 4))
    plt.pcolormesh(t, f/1e3, S_plot, shading="auto", cmap=cmap, vmin=vmin, vmax=vmax)
    if fmax_khz is not None:
        plt.ylim([0, fmax_khz])
    plt.ylabel("Frequency (kHz)")
    if start_label:
        plt.xlabel(f"Time since {start_label} (s)")
    else:
        plt.xlabel("Time (s)")
    plt.colorbar(label=label)
    plt.title(f"Channel {channel_index} Spectrogram")
    out_path = f"{save_root}spectrogram_ch{channel_index}_{safe_start}.png"
    if os.path.dirname(out_path):
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
    plt.tight_layout()
    plt.savefig(out_path, dpi=400)
    plt.close()
    return f, t, S_plot
