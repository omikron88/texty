#!/usr/bin/env python3
"""Build a mono zero-crossing signal from two recordings of one tape track."""

import argparse
import math
from pathlib import Path

import numpy as np
from scipy import ndimage, signal
from scipy.io import wavfile


def alignment(audio, level, floor, rate, max_skew_ms, polarity):
    """Estimate time correction to add to right-channel crossings."""
    window = max(1, round(0.20 * rate))
    limit = min(round(max_skew_ms * rate / 1000), window // 4)
    lags = np.arange(-limit, limit + 1)
    centers, correlations = [], []
    for start in range(0, len(audio), window):
        stop = min(start + window, len(audio))
        if stop - start < 2 * limit + 16:
            continue
        if np.any(np.median(level[start:stop], axis=0) < floor):
            continue
        left, right = audio[start:stop].T
        norm = np.linalg.norm(left) * np.linalg.norm(right)
        if norm <= 0:
            continue
        corr = signal.correlate(left, right, method="fft") / norm
        centers.append((start + stop - 1) / 2)
        correlations.append(corr[len(left) - 1 + lags])

    direction = -1 if polarity == "invert" else 1
    if not correlations:
        return np.array([0]), np.array([0]), direction

    correlations = np.asarray(correlations)
    if polarity == "auto":
        positive = np.median(correlations.max(axis=1))
        negative = np.median(-correlations.min(axis=1))
        if negative > positive + 0.05:
            direction = -1

    correlations *= direction
    # Prefer the nearest peak when a periodic tone gives several similar peaks.
    penalty = 0.04 * np.abs(lags) / max(1, limit)
    best = (correlations - penalty).argmax(axis=1)
    reliable = correlations[np.arange(len(best)), best] >= 0.45
    if not reliable.any():
        return np.array([0]), np.array([0]), direction
    offsets = ndimage.median_filter(lags[best[reliable]], size=3, mode="nearest")
    return np.asarray(centers)[reliable], offsets, direction


def crossings(track, level, floor):
    """Confirm a polarity change with hysteresis and backdate it to zero."""
    threshold = np.maximum(0.15 * level, 0.30 * floor)
    confirmed = np.flatnonzero((np.abs(track) > threshold) & (level >= floor))
    states = track[confirmed] >= 0
    changes = confirmed[1:][states[1:] != states[:-1]]
    zeros = np.flatnonzero(np.diff(track >= 0)) + 1
    edges = zeros[np.searchsorted(zeros, changes, side="right") - 1]
    return edges[level[edges] >= floor]


def combine(audio, rate, min_gap_ms, max_skew_ms, gate, polarity):
    if len(audio) == 0:
        return np.empty(0, dtype=np.int16), (0, 0, 0), (0, 0), 1

    # A centered local mean removes DC without shifting the tape timing.
    audio = audio.astype(np.float32)
    baseline_width = max(3, round(0.012 * rate) | 1)
    audio -= ndimage.uniform_filter1d(audio, baseline_width, axis=0)
    width = max(1, round(0.002 * rate))
    level = np.sqrt(ndimage.uniform_filter1d(audio * audio, width, axis=0))
    sampled_level = level[::max(1, width // 2)]
    reference = np.maximum(np.percentile(sampled_level, 80, axis=0),
                           0.20 * sampled_level.max(axis=0))
    # Use a common floor so a silent channel cannot normalize its noise to 100%.
    floor = gate * reference.max()
    scale = np.maximum(reference, 0.25 * reference.max())
    centers, offsets, direction = alignment(audio, level, floor, rate, max_skew_ms, polarity)
    audio[:, 1] *= direction

    edges = [crossings(audio[:, ch], level[:, ch], floor) for ch in range(2)]
    right_times = edges[1] + np.interp(edges[1], centers, offsets)
    times = (edges[0], np.rint(right_times).astype(int))
    signs = [audio[edges[ch], ch] >= 0 for ch in range(2)]
    left_times_on_right = times[0] - np.interp(times[0], centers, offsets)
    right_lookup = np.clip(np.rint(left_times_on_right).astype(int), 0, len(audio) - 1)
    min_gap = max(1, round(min_gap_ms * rate / 1000))
    match = min(min_gap // 2, round(0.10 * rate / 1000))

    cursors = [0, 0]
    accepted, output_signs = [], []
    count = [0, 0, 0]  # Left, right, and corroborated by both channels.
    active = int(reference[1] > 1.25 * reference[0])
    sizes = [len(t) for t in times]

    while cursors[0] < sizes[0] or cursors[1] < sizes[1]:
        a, b = cursors
        t0 = times[0][a] if a < sizes[0] else len(audio) + rate
        t1 = times[1][b] if b < sizes[1] else len(audio) + rate
        paired = (
            a < sizes[0] and b < sizes[1]
            and abs(t0 - t1) <= match and signs[0][a] == signs[1][b]
        )
        first = int(t1 < t0)
        t = min(t0, t1)
        if 0 < t < len(audio):
            right_sample = edges[1][b] if first else right_lookup[a]
            strengths = (level[t, 0], level[right_sample, 1])
            other = 1 - active
            if strengths[other] > floor and (
                strengths[active] <= floor
                or strengths[other] * scale[active] > 1.25 * strengths[active] * scale[other]
            ):
                active = other

            if paired or first == active:
                ch = active if paired else first
                i = cursors[ch]
                at, positive = times[ch][i], signs[ch][i]
                spaced = not accepted or at - accepted[-1] >= min_gap
                alternating = not output_signs or positive != output_signs[-1]
                if spaced and alternating and 0 < at < len(audio):
                    accepted.append(at)
                    output_signs.append(positive)
                    count[ch] += 1
                    count[2] += int(paired)

        if paired:
            cursors[0] += 1
            cursors[1] += 1
        else:
            cursors[first] += 1

    mono = np.zeros(len(audio), dtype=np.int16)
    if accepted:
        mono[:accepted[0]] = -24000 if output_signs[0] else 24000
        for start, stop, positive in zip(accepted, [*accepted[1:], len(audio)], output_signs):
            mono[start:stop] = 24000 if positive else -24000
    return mono, count, (int(offsets.min()), int(offsets.max())), direction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="stereo PCM or floating-point WAV")
    parser.add_argument("output", type=Path, help="new mono 16-bit PCM WAV")
    parser.add_argument("--min-gap-ms", type=float, default=0.16,
                        help="minimum time between output crossings (default: 0.16)")
    parser.add_argument("--max-skew-ms", type=float, default=0.25,
                        help="maximum correction for right-channel delay (default: 0.25)")
    parser.add_argument("--gate", type=float, default=0.10,
                        help="minimum signal level relative to active RMS (default: 0.10)")
    parser.add_argument("--polarity", choices=("auto", "same", "invert"), default="auto",
                        help="right-channel polarity (default: auto)")
    args = parser.parse_args()
    for name in ("min_gap_ms", "max_skew_ms", "gate"):
        value = getattr(args, name)
        if not math.isfinite(value) or value < 0:
            parser.error(f"--{name.replace('_', '-')} must be finite and nonnegative")
    if args.gate >= 1:
        parser.error("--gate must be less than 1")

    try:
        rate, audio = wavfile.read(args.input)
        if audio.ndim != 2 or audio.shape[1] != 2:
            parser.error("input must be a two-channel WAV")
        if rate <= 0:
            parser.error("input must have a positive sample rate")
        if audio.dtype == np.uint8:
            audio = audio.astype(np.float32) - 128
        if audio.dtype.kind == "f":
            if not np.isfinite(audio).all():
                parser.error("input contains non-finite samples")
            peak = np.max(np.abs(audio), initial=0)
            if peak:
                audio /= peak
        mono, count, offsets, direction = combine(
            audio, rate, args.min_gap_ms, args.max_skew_ms, args.gate, args.polarity
        )
        with args.output.open("xb") as file:
            wavfile.write(file, rate, mono)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    print(f"{rate} Hz, {len(mono) / rate:.3f} s, {sum(count[:2])} crossings "
          f"(L {count[0]}, R {count[1]}, matched {count[2]})")
    print(f"Right-channel timing correction: {offsets[0]:+d} to {offsets[1]:+d} samples"
          f"{', polarity inverted' if direction == -1 else ''}")


if __name__ == "__main__":
    main()
