#!/usr/bin/env python3
"""Estimate principal frequency of 88 piano WAV samples and rename by key.

This script:
1. Reads each .wav in an input directory.
2. Estimates the principal frequency using an FFT-based method.
3. Sorts all files by estimated frequency (low to high).
4. Copies them to output names A0.wav ... C8.wav.
"""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class SampleAnalysis:
    src_path: Path
    frequency_hz: float
    source_label: str
    candidates_hz: list[float]


def piano_key_names() -> list[str]:
    """Return full 88-key piano names from A0 to C8."""
    chromatic = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    keys = ["A0", "A#0", "B0"]
    for octave in range(1, 8):
        for note in chromatic:
            keys.append(f"{note}{octave}")
    keys.append("C8")
    return keys


def read_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        sample_rate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sample_width == 1:
        data = np.frombuffer(raw, dtype=np.uint8).astype(np.float64)
        data = (data - 128.0) / 128.0
    elif sample_width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif sample_width == 3:
        u8 = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        i32 = (
            u8[:, 0].astype(np.int32)
            | (u8[:, 1].astype(np.int32) << 8)
            | (u8[:, 2].astype(np.int32) << 16)
        )
        sign = i32 & 0x800000
        i32 = i32 - (sign << 1)
        data = i32.astype(np.float64) / 8388608.0
    elif sample_width == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    else:
        raise ValueError(f"Unsupported sample width: {sample_width}")

    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data, sample_rate


def estimate_frequency_fft(samples: np.ndarray, sample_rate: int) -> float:
    """Estimate fundamental using autocorrelation via FFT."""
    if samples.size == 0:
        return 0.0

    start = int(0.05 * sample_rate)
    stop = min(len(samples), start + int(1.0 * sample_rate))
    segment = samples[start:stop] if stop - start >= 2048 else samples
    if segment.size < 2048:
        return 0.0

    segment = segment - np.mean(segment)
    segment = segment * np.hanning(segment.size)

    n_fft = 1 << int(np.ceil(np.log2(segment.size * 2)))
    spectrum = np.fft.rfft(segment, n=n_fft)
    power = np.abs(spectrum) ** 2
    ac = np.fft.irfft(power, n=n_fft).real

    if ac.size == 0 or ac[0] <= 0:
        return 0.0

    min_freq = 25.0
    max_freq = 4200.0
    min_lag = max(1, int(sample_rate / max_freq))
    max_lag = min(ac.size // 2 - 2, int(sample_rate / min_freq))
    if max_lag <= min_lag:
        return 0.0

    lags = np.arange(min_lag + 1, max_lag - 1)
    corr = ac / ac[0]
    local_max_mask = (corr[lags] > corr[lags - 1]) & (corr[lags] >= corr[lags + 1])
    strong = local_max_mask & (corr[lags] > 0.15)
    peak_lags = lags[strong]

    if peak_lags.size > 0:
        vals = corr[peak_lags]
        best_val = vals.max()
        near = peak_lags[vals >= best_val * 0.92]
        best_lag = int(near.min())
    else:
        best_lag = int(np.argmax(corr[min_lag : max_lag + 1]) + min_lag)

    # Parabolic interpolation for sub-sample lag estimate.
    delta = 0.0
    if 1 <= best_lag < ac.size - 1:
        y1, y2, y3 = ac[best_lag - 1], ac[best_lag], ac[best_lag + 1]
        denom = y1 - 2 * y2 + y3
        if denom != 0:
            delta = 0.5 * (y1 - y3) / denom

    return sample_rate / (best_lag + delta)


def estimate_frequency_candidates(
    samples: np.ndarray, sample_rate: int, max_candidates: int = 24
) -> list[float]:
    """Return candidate fundamental frequencies from autocorrelation peaks."""
    if samples.size == 0:
        return []

    start = int(0.05 * sample_rate)
    stop = min(len(samples), start + int(1.0 * sample_rate))
    segment = samples[start:stop] if stop - start >= 2048 else samples
    if segment.size < 2048:
        return []

    segment = segment - np.mean(segment)
    segment = segment * np.hanning(segment.size)

    n_fft = 1 << int(np.ceil(np.log2(segment.size * 2)))
    spectrum = np.fft.rfft(segment, n=n_fft)
    power = np.abs(spectrum) ** 2
    ac = np.fft.irfft(power, n=n_fft).real
    if ac.size == 0 or ac[0] <= 0:
        return []

    min_freq = 25.0
    max_freq = 4200.0
    min_lag = max(1, int(sample_rate / max_freq))
    max_lag = min(ac.size // 2 - 2, int(sample_rate / min_freq))
    if max_lag <= min_lag:
        return []

    corr = ac / ac[0]
    lags = np.arange(min_lag + 1, max_lag - 1)
    local_max_mask = (corr[lags] > corr[lags - 1]) & (corr[lags] >= corr[lags + 1])
    strong = local_max_mask & (corr[lags] > 0.06)
    peak_lags = lags[strong]
    if peak_lags.size == 0:
        return []

    vals = corr[peak_lags]
    order = np.argsort(vals)[::-1]
    freqs: list[float] = []
    seen: set[int] = set()
    for idx in order[: max_candidates * 2]:
        lag = int(peak_lags[idx])
        # Keep separated bins to avoid near-duplicates.
        if any(abs(lag - s) <= 2 for s in seen):
            continue
        seen.add(lag)
        freqs.append(sample_rate / lag)
        if len(freqs) >= max_candidates:
            break
    return freqs


def label_from_filename(path: Path) -> str:
    m = re.search(r"__([a-g]\d)\.wav$", path.name.lower())
    if not m:
        raise ValueError(f"Unexpected sample filename format: {path.name}")
    return m.group(1)


def build_expected_slots() -> list[str]:
    return piano_key_names()


def key_to_frequency(target_key: str) -> float:
    """Equal-tempered frequency for key name (A0..C8)."""
    m = re.fullmatch(r"([A-G])(#?)(\d)", target_key)
    if not m:
        raise ValueError(f"Unexpected target key format: {target_key}")
    note, sharp, octave = m.group(1), m.group(2), int(m.group(3))
    semitone = {
        "C": 0,
        "C#": 1,
        "D": 2,
        "D#": 3,
        "E": 4,
        "F": 5,
        "F#": 6,
        "G": 7,
        "G#": 8,
        "A": 9,
        "A#": 10,
        "B": 11,
    }[note + sharp]
    midi = (octave + 1) * 12 + semitone
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def pick_best_candidate(sample: SampleAnalysis, target_key: str) -> float:
    target = key_to_frequency(target_key)
    candidates = sample.candidates_hz or [sample.frequency_hz]
    # Minimize distance in semitones (log-frequency).
    return min(candidates, key=lambda f: abs(12.0 * np.log2(max(f, 1e-9) / target)))


def assign_by_label_structure(analyses: list[SampleAnalysis]) -> list[SampleAnalysis]:
    by_label: dict[str, list[SampleAnalysis]] = {}
    for item in analyses:
        by_label.setdefault(item.source_label, []).append(item)

    # For duplicated labels (A,C,D,F,G per octave), lower freq -> natural, higher -> sharp.
    assigned: dict[str, SampleAnalysis] = {}
    duplicate_naturals = {"a", "c", "d", "f", "g"}

    for label, group in by_label.items():
        letter = label[0]
        octave = label[1]
        if len(group) == 2 and letter in duplicate_naturals:
            nat_key = f"{letter.upper()}{octave}"
            sharp_key = f"{letter.upper()}#{octave}"
            s1, s2 = group[0], group[1]

            s1_nat = pick_best_candidate(s1, nat_key)
            s2_sharp = pick_best_candidate(s2, sharp_key)
            cost_a = abs(12.0 * np.log2(max(s1_nat, 1e-9) / key_to_frequency(nat_key))) + abs(
                12.0 * np.log2(max(s2_sharp, 1e-9) / key_to_frequency(sharp_key))
            )

            s2_nat = pick_best_candidate(s2, nat_key)
            s1_sharp = pick_best_candidate(s1, sharp_key)
            cost_b = abs(12.0 * np.log2(max(s2_nat, 1e-9) / key_to_frequency(nat_key))) + abs(
                12.0 * np.log2(max(s1_sharp, 1e-9) / key_to_frequency(sharp_key))
            )

            if cost_a <= cost_b:
                assigned[nat_key] = SampleAnalysis(
                    src_path=s1.src_path,
                    frequency_hz=s1_nat,
                    source_label=s1.source_label,
                    candidates_hz=s1.candidates_hz,
                )
                assigned[sharp_key] = SampleAnalysis(
                    src_path=s2.src_path,
                    frequency_hz=s2_sharp,
                    source_label=s2.source_label,
                    candidates_hz=s2.candidates_hz,
                )
            else:
                assigned[nat_key] = SampleAnalysis(
                    src_path=s2.src_path,
                    frequency_hz=s2_nat,
                    source_label=s2.source_label,
                    candidates_hz=s2.candidates_hz,
                )
                assigned[sharp_key] = SampleAnalysis(
                    src_path=s1.src_path,
                    frequency_hz=s1_sharp,
                    source_label=s1.source_label,
                    candidates_hz=s1.candidates_hz,
                )
        elif len(group) == 1:
            key = f"{letter.upper()}{octave}"
            base = group[0]
            assigned[key] = SampleAnalysis(
                src_path=base.src_path,
                frequency_hz=pick_best_candidate(base, key),
                source_label=base.source_label,
                candidates_hz=base.candidates_hz,
            )
        else:
            raise ValueError(
                f"Unexpected sample count for label {label}: {len(group)}. "
                "Expected 1 or 2."
            )

    ordered: list[SampleAnalysis] = []
    for key in build_expected_slots():
        if key not in assigned:
            raise ValueError(f"Could not assign sample for target key {key}")
        ordered.append(assigned[key])
    return ordered


def analyze_directory(input_dir: Path) -> list[SampleAnalysis]:
    wavs = sorted(input_dir.glob("*.wav"))
    if len(wavs) != 88:
        raise ValueError(f"Expected 88 wav files, found {len(wavs)} in {input_dir}")

    analyses: list[SampleAnalysis] = []
    for wav_path in wavs:
        samples, sr = read_wav_mono(wav_path)
        freq = estimate_frequency_fft(samples, sr)
        cand = estimate_frequency_candidates(samples, sr)
        analyses.append(
            SampleAnalysis(
                src_path=wav_path,
                frequency_hz=freq,
                source_label=label_from_filename(wav_path),
                candidates_hz=cand,
            )
        )

    return assign_by_label_structure(analyses)


def copy_with_key_names(analyses: list[SampleAnalysis], output_dir: Path, dry_run: bool) -> None:
    keys = piano_key_names()
    if len(analyses) != len(keys):
        raise ValueError(f"Need {len(keys)} analyses, got {len(analyses)}")

    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)

    rows = [("new_key", "output_file", "frequency_hz", "source_file")]
    for idx, (key, analysis) in enumerate(zip(keys, analyses)):
        out_name = f"{idx:02d}_{key}.wav"
        rows.append((key, out_name, f"{analysis.frequency_hz:.6f}", analysis.src_path.name))
        if not dry_run:
            shutil.copy2(analysis.src_path, output_dir / out_name)

    if not dry_run:
        with (output_dir / "mapping.csv").open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sort 88 piano samples by detected principal frequency and rename to A0..C8"
    )
    parser.add_argument("--input", default="samp", help="Directory containing 88 .wav files")
    parser.add_argument(
        "--output", default="renamed_piano", help="Directory for renamed/copied files"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Only print mapping; do not copy files"
    )
    args = parser.parse_args()

    analyses = analyze_directory(Path(args.input))
    copy_with_key_names(analyses, Path(args.output), dry_run=args.dry_run)

    print("Assigned order:")
    for key, analysis in zip(piano_key_names(), analyses):
        print(f"{key:>3}  {analysis.frequency_hz:9.3f} Hz  <- {analysis.src_path.name}")

    if not args.dry_run:
        print(f"\nCopied renamed files to: {args.output}")
        print(f"Mapping CSV: {Path(args.output) / 'mapping.csv'}")


if __name__ == "__main__":
    main()
