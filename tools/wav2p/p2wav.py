#!/usr/bin/env python3
"""Převod obrazu paměti ZX81 .p na kazetový záznam WAV."""

import argparse
import struct
import unicodedata
import wave
from pathlib import Path

if __package__:
    from .wav2p import BASE, BASIC_START, FORMATS, MAX_NAME_LENGTH, ZX81_CHARS, word
else:
    from wav2p import BASE, BASIC_START, FORMATS, MAX_NAME_LENGTH, ZX81_CHARS, word

SAMPLE_RATE = 48_000
HALF_PULSE_US = 150
BIT_GAP_US = 1300
LEAD_SECONDS = 6
TAIL_SECONDS = 1
SILENCE = b"\x00\x00"
HIGH = struct.pack("<h", 16_384)
LOW = struct.pack("<h", -16_384)


def encode_name(name, tape_format):
    name = "".join(
        char for char in unicodedata.normalize("NFD", name)
        if not unicodedata.combining(char)
    )
    if tape_format == "zx81":
        name = name.upper().replace("_", " ")

    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise ValueError(f"Jméno na kazetě musí mít 1 až {MAX_NAME_LENGTH} znaků.")

    encoded = bytearray()
    for char in name:
        if tape_format == "zx81":
            code = ZX81_CHARS.find(char)
        else:
            code = ord(char) if " " <= char <= "~" else -1
        if code < 0:
            raise ValueError(f"Znak {char!r} nelze zapsat ve formátu {tape_format}. "
                             "Zadejte jiné jméno pomocí --name.")
        encoded.append(code)
    encoded[-1] |= 0x80
    return name, bytes(encoded)


def read_program(path):
    data = path.read_bytes()
    if len(data) < BASIC_START - BASE or data[0] != 0:
        raise ValueError("Vstup nemá platnou hlavičku obrazu paměti ZX81.")
    expected = word(data, 11) - BASE
    if len(data) != expected:
        raise ValueError(
            f"Délka .p je {len(data)} B, podle E_LINE má být {expected} B."
        )
    return data


def bit_waveform(pulses):
    # Zaokrouhlujeme polohu hran, aby se délka pulzů postupně neposouvala.
    pcm = bytearray()
    previous = 0
    for half in range(1, 2 * pulses + 1):
        end = round(half * HALF_PULSE_US * SAMPLE_RATE / 1_000_000)
        pcm.extend((HIGH if half % 2 else LOW) * (end - previous))
        previous = end
    total = round((2 * pulses * HALF_PULSE_US + BIT_GAP_US) * SAMPLE_RATE / 1_000_000)
    pcm.extend(SILENCE * (total - previous))
    return bytes(pcm)


def write_wave(path, tape, tape_format):
    waveforms = (bit_waveform(4), bit_waveform(9))
    shifts = range(7, -1, -1) if tape_format == "zx81" else range(8)
    stop = b"" if tape_format == "zx81" else waveforms[1]

    with path.open("xb") as file, wave.open(file, "wb") as wav:
        wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        wav.writeframesraw(SILENCE * (LEAD_SECONDS * SAMPLE_RATE))
        for byte in tape:
            bursts = (waveforms[(byte >> bit) & 1] for bit in shifts)
            wav.writeframesraw(b"".join(bursts) + stop)
        wav.writeframesraw(SILENCE * (TAIL_SECONDS * SAMPLE_RATE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path, help="vstupní soubor .p")
    parser.add_argument("output", type=Path, nargs="?",
                        help="výstupní WAV (výchozí je název vstupu s příponou .wav)")
    parser.add_argument("--name", help="jméno na kazetě (výchozí je název vstupu bez přípony)")
    parser.add_argument("--format", choices=FORMATS, default="zx81",
                        help="zx81 = MSB první, lsb-stop = LSB první se stop bitem 1")
    args = parser.parse_args()

    try:
        output = args.output or args.program.with_suffix(".wav")
        name = args.program.stem if args.name is None else args.name
        name, encoded = encode_name(name, args.format)
        data = read_program(args.program)
        write_wave(output, encoded + data, args.format)
        print(f"Uloženo do {output} se jménem na kazetě {name!r} ({len(data)} B dat).")
    except (OSError, ValueError, wave.Error) as error:
        parser.exit(1, f"Chyba: {error}\n")


if __name__ == "__main__":
    main()
