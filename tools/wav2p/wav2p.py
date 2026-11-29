#!/usr/bin/env python3
"""Převod kazetového záznamu ZX81 z PCM WAV na obraz paměti .p."""

import argparse
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

BASE = 0x4009
BASIC_START = 0x407D
MAX_NAME_LENGTH = 127
ZX81_CHARS = (
    ' ▘▝▀▖▌▞▛▒▚▐"£$:?()><=+-*/;,.0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
)
FORMATS = ("zx81", "lsb-stop")


@dataclass(frozen=True)
class PulseAnomaly:
    time: float
    byte_offset: int
    bit: int
    count: int
    expected: int

    @property
    def description(self):
        location = f".p +0x{self.byte_offset:04X}" if self.byte_offset >= 0 else "jméno"
        bit = "stop bit" if self.bit == 8 else f"bit {self.bit}"
        return f"{location}, {bit}, {self.count} pulzů místo {self.expected}"


@dataclass(frozen=True)
class Reading:
    start: float
    name: str
    format: str
    data: bytes
    issues: tuple[str, ...]
    anomalies: tuple[PulseAnomaly, ...]

    @property
    def quality(self):
        return len(self.issues), len(self.anomalies)


def read_pcm(path):
    with wave.open(str(path), "rb") as wav:
        rate = wav.getframerate()
        channels = wav.getnchannels()
        width = wav.getsampwidth()
        raw = wav.readframes(wav.getnframes())

    if rate < 8000:
        raise ValueError("Vzorkovací frekvence musí být alespoň 8 kHz.")
    if not raw:
        raise ValueError("WAV je prázdný.")
    if width == 3:
        # Nejvyšších 16 bitů z každého podepsaného 24bitového vzorku.
        raw = np.frombuffer(raw, dtype="u1").reshape(-1, 3)[:, 1:].tobytes()
        width = 2
    samples = np.frombuffer(raw, dtype={1: "u1", 2: "<i2", 4: "<i4"}[width])
    return rate, samples.reshape(-1, channels)


def pulse_groups(samples, rate):
    probe = samples[::max(1, len(samples) // 100_000)]
    low, center, high = np.percentile(probe, (1, 50, 99))
    if low == high:
        low, high = float(samples.min()), float(samples.max())
    # Dva směry hran a několik prahů pomáhají při zkreslení a kolísání úrovně.
    for extreme in (low, high):
        if extreme == center:
            continue
        for fraction in (0.10, 0.16, 0.24):
            level = center + fraction * (extreme - center)
            active = samples > level if extreme > center else samples < level
            edges = np.flatnonzero(active[1:] & ~active[:-1]) + 1
            if active[0]:
                edges = np.r_[0, edges]
            pauses = np.flatnonzero(np.diff(edges) >= rate * 0.080) + 1
            for segment in np.split(edges, pauses):
                if len(segment) < 8 * (BASIC_START - BASE):
                    continue
                # Mezera mezi skupinami je delší než perioda pulzu (~0,3 ms).
                starts = np.r_[0, np.flatnonzero(np.diff(segment) >= rate * 0.00075) + 1]
                counts = np.diff(np.r_[starts, len(segment)])
                if len(counts) >= 8 * (BASIC_START - BASE):
                    yield segment[starts], counts


def word(data, offset, order="little"):
    return int.from_bytes(data[offset:offset + 2], order)


def tape_name(data, format):
    end = next((i for i, value in enumerate(data[:MAX_NAME_LENGTH]) if value & 0x80), None)
    if end is None:
        return None
    codes = [value & 0x7F for value in data[:end + 1]]
    if format == "lsb-stop":
        if any(code < 32 or code > 126 for code in codes):
            return None
        name = "".join(map(chr, codes))
    else:
        name = "".join(
            ZX81_CHARS[code] if code < len(ZX81_CHARS) else f"\\x{code:02x}"
            for code in codes
        )
    return name, end + 1


def structure_issues(data, display, variables):
    issues = []
    pos = BASIC_START - BASE
    previous = -1
    while pos < display:
        number = word(data, pos, "big")
        length = word(data, pos + 2)
        end = pos + 4 + length
        if (pos + 4 >= display or not previous < number <= 9999
                or length == 0 or end > display or data[end - 1] != 0x76):
            issues.append(f"porušená struktura BASIC na adrese ${BASE + pos:04X}")
            break
        previous = number
        pos = end

    screen = data[display:variables]
    rows = screen.split(b"\x76")
    if len(rows) != 26 or rows[0] or rows[-1] or any(len(row) > 32 for row in rows):
        issues.append("nestandardní struktura obrazovky D_FILE")
    if data[-1] != 0x80:
        issues.append("chybí koncový bajt oblasti proměnných 0x80")
    return tuple(issues)


def decode_segment(starts, counts, rate, format):
    stride = 8 if format == "zx81" else 9
    bits = counts >= 7
    # Zkusíme přeskočit krátký šum těsně před začátkem jména.
    for skip in range(min(32, len(bits))):
        nframes = (len(bits) - skip) // stride
        frames = bits[skip:skip + nframes * stride].reshape(-1, stride)
        order = "big" if format == "zx81" else "little"
        raw = np.packbits(frames[:, :8], axis=1, bitorder=order).tobytes()
        named = tape_name(raw, format)
        if named is None:
            continue
        name, header = named
        data = raw[header:]
        if len(data) < BASIC_START - BASE or data[0] != 0:
            continue
        display, variables, length = (word(data, offset) - BASE for offset in (3, 7, 11))
        if not BASIC_START - BASE <= display <= variables < length <= len(data):
            continue
        end = header + length
        if stride == 9 and not frames[:end, 8].all():
            continue

        pulses = counts[skip:skip + end * stride]
        # Podle polarity může doznívání přidat jednu hranu ke každému bitu.
        short = np.where(bits[skip:skip + end * stride], 9, 4)
        expected = short + (np.count_nonzero(pulses == short + 1)
                            > np.count_nonzero(pulses == short))
        anomalies = []
        for index in np.flatnonzero(pulses != expected):
            byte, bit = divmod(int(index), stride)
            anomalies.append(PulseAnomaly(
                starts[skip + index] / rate, byte - header,
                7 - bit if format == "zx81" else bit,
                int(pulses[index]), int(expected[index]),
            ))
        return Reading(
            starts[skip] / rate, name, format, data[:length],
            structure_issues(data[:length], display, variables),
            tuple(anomalies),
        )
    return None


def passages(samples, rate, formats):
    readings = []
    # Kanály čteme samostatně, aby se protifázové signály nevyrušily.
    for channel in samples.T:
        for starts, counts in pulse_groups(channel, rate):
            for format in formats:
                reading = decode_segment(starts, counts, rate, format)
                if reading:
                    readings.append(reading)

    groups = []
    for reading in sorted(readings, key=lambda item: item.start):
        if not groups or reading.start - groups[-1][0].start > 0.080:
            groups.append([])
        groups[-1].append(reading)
    return groups


def choose(groups, block, audacity_labels=None):
    if not groups:
        raise ValueError("Nenalezen úplný blok s platnou hlavičkou a délkou E_LINE.")
    if block is not None and not 1 <= block <= len(groups):
        raise ValueError(f"Číslo průchodu musí být od 1 do {len(groups)}.")

    best_by_passage = []
    labels = []
    for index, group in enumerate(groups, 1):
        best = min(group, key=lambda item: item.quality)
        candidates = {item.data: item for item in group if item.quality == best.quality}
        best_by_passage.append((best, candidates))
        print(
            f"Průchod {index} ({best.start:.3f} s): {best.name!r}, "
            f"{len(best.data)} B, {best.format}, "
            f"{len(best.issues)} odchylek ve struktuře, "
            f"{len(best.anomalies)} nepravidelných skupin pulzů.",
            file=sys.stderr,
        )
        for number, anomaly in enumerate(best.anomalies):
            time = f"{anomaly.time:.6f}"
            if number < 12:
                print(f"  {time} s | {anomaly.description}", file=sys.stderr)
            if audacity_labels is not None:
                labels.append(f"{time}\t{time}\tPrůchod {index}, {anomaly.description}\n")
        if len(best.anomalies) > 12:
            print(f"  Dalších {len(best.anomalies) - 12} skupin v tomto průchodu.",
                  file=sys.stderr)

    if audacity_labels is not None:
        with audacity_labels.open("x", encoding="utf-8", newline="\n") as file:
            file.writelines(labels)
        print(f"Uloženo {len(labels)} štítků pro Audacity do {audacity_labels}.", file=sys.stderr)

    if block is None and len({best.name for best, _ in best_by_passage}) > 1:
        raise ValueError("Nalezeno více jmen. Vyberte průchod pomocí --block.")
    selected = best_by_passage if block is None else [best_by_passage[block - 1]]
    quality = min(best.quality for best, _ in selected)
    strongest = [candidates for best, candidates in selected if best.quality == quality]
    shared = set(strongest[0]).intersection(*strongest[1:])
    if len(shared) != 1:
        raise ValueError(
            "Nejlépe hodnocená čtení se rozcházejí. Zkuste vybrat průchod pomocí --block."
        )

    data = shared.pop()
    result = strongest[0][data]
    matching = sum(set(candidates) == {data} for _, candidates in best_by_passage)
    print(f"Jednoznačná shoda s výstupem: {matching} z {len(groups)} průchodů.", file=sys.stderr)
    if len(groups) > matching:
        print("Varování: některá čtení se rozcházejí nebo jsou nejednoznačná.", file=sys.stderr)
    for issue in result.issues:
        print(f"Varování: {issue}.", file=sys.stderr)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, help="vstupní PCM WAV")
    parser.add_argument("output", type=Path, nargs="?", help="výstupní soubor .p")
    parser.add_argument("--format", choices=("auto", *FORMATS), default="auto",
                        help="zx81 = MSB první, lsb-stop = LSB první se stop bitem 1")
    parser.add_argument("--block", type=int, help="vybrat průchod podle čísla (od 1)")
    parser.add_argument("--audacity-labels", type=Path, metavar="ŠTÍTKY.txt",
                        help="exportovat časy nepravidelných pulzů ze všech průchodů pro Audacity")
    args = parser.parse_args()

    try:
        output = args.output or args.wav.with_suffix(".p")
        if args.audacity_labels is not None and args.audacity_labels.resolve() == output.resolve():
            raise ValueError("Pro štítky a soubor .p zadejte různé cesty.")
        formats = FORMATS if args.format == "auto" else (args.format,)
        rate, samples = read_pcm(args.wav)
        result = choose(passages(samples, rate, formats), args.block, args.audacity_labels)
        with output.open("xb") as file:
            file.write(result.data)
        print(f"Uloženo {len(result.data)} B do {output}.")
    except (OSError, EOFError, ValueError, wave.Error) as error:
        parser.exit(1, f"Chyba: {error}\n")


if __name__ == "__main__":
    main()
