#!/usr/bin/env python3
"""Compare matched PCM16 WAV captures without cropping, resampling or level alignment.

Metrics only: a valid measurement is not a native-parity verdict.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import wave

import numpy as np

# shortcut: whole-event FFT is bounded to 4194304 frames; use windowed analysis for longer recordings.
MAX_FRAMES = 1 << 22
MAX_BYTES = MAX_FRAMES * 4 + (1 << 20)


def dbfs(values):
    return [20.0 * float(np.log10(value)) if value > 0 else None for value in values]


def load_pcm(path):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('WAV exceeds bounded capture byte size')
    with path.open('rb') as source:
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('WAV grew beyond bounded capture byte size')
    with wave.open(io.BytesIO(data), 'rb') as capture:
        rate, channels, frames = capture.getframerate(), capture.getnchannels(), capture.getnframes()
        if capture.getsampwidth() != 2 or capture.getcomptype() != 'NONE' or channels not in (1, 2):
            raise ValueError('requires uncompressed PCM16 mono/stereo WAV')
        if rate <= 0 or frames <= 0 or frames > MAX_FRAMES:
            raise ValueError('requires positive rate and 1..4194304 frames')
        payload = capture.readframes(frames)
        if len(payload) != frames * channels * 2:
            raise ValueError('truncated PCM capture')
    raw = np.frombuffer(payload, dtype='<i2').reshape(frames, channels)
    samples = raw.astype(np.float64) / 32768.0
    rms = np.sqrt(np.mean(samples * samples, axis=0))
    metadata = {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest(),
                'sample_rate': rate, 'channels': channels, 'frames': frames,
                'duration_ms': frames * 1000.0 / rate, 'rms_dbfs': dbfs(rms),
                'peak_dbfs': dbfs(np.max(np.abs(samples), axis=0)),
                'rail_samples': np.sum((raw == -32768) | (raw == 32767), axis=0).tolist()}
    return samples, metadata


def compare(reference_path, observed_path):
    reference, first = load_pcm(reference_path)
    observed, second = load_pcm(observed_path)
    if any(first[key] != second[key] for key in ('sample_rate', 'channels', 'frames')):
        raise ValueError('captures must have equal sample rate, channels and frame count; no implicit conversion')
    frames = first['frames']
    nfft = 1 << (2 * frames - 1).bit_length()
    reference_fft = np.fft.rfft(reference, n=nfft, axis=0)
    observed_fft = np.fft.rfft(observed, n=nfft, axis=0)
    reference_magnitude = np.abs(reference_fft)
    reference_norm = np.linalg.norm(reference_magnitude, axis=0)
    spectral_error = np.linalg.norm(np.abs(observed_fft) - reference_magnitude, axis=0)
    spectral_relative = [float(error / norm) if norm > 0 else None for error, norm in zip(spectral_error, reference_norm)]
    level_delta = [b - a if a is not None and b is not None else None for a, b in zip(first['rms_dbfs'], second['rms_dbfs'])]
    difference = observed - reference
    raw_error = dbfs(np.sqrt(np.mean(difference * difference, axis=0)))
    # Never mix stereo channels: antiphase recordings would cancel their event.
    channel = int(np.argmax(np.sum(reference * reference, axis=0)))
    energy = float(np.linalg.norm(reference[:, channel]) * np.linalg.norm(observed[:, channel]))
    lag = None
    correlation = None
    if energy > 0:
        cross = np.fft.irfft(observed_fft[:, channel] * reference_fft[:, channel].conj(), n=nfft)
        positive = int(np.argmax(np.abs(cross[:frames])))
        peak = positive
        if frames > 1:
            negative = nfft - frames + 1 + int(np.argmax(np.abs(cross[-frames + 1:])))
            if abs(cross[negative]) > abs(cross[positive]):
                peak = negative
        lag = peak if peak < frames else peak - nfft
        correlation = float(cross[peak] / energy)
    return {'scope': 'measurement only; no native-parity thresholds or verdict',
            'reference': first, 'observed': second, 'level_delta_db': level_delta,
            'raw_error_rms_dbfs': raw_error, 'spectral_magnitude_relative_l2': spectral_relative,
            'lag_frames': lag, 'lag_ms': lag * 1000.0 / first['sample_rate'] if lag is not None else None,
            'correlation': correlation, 'timing_channel': channel,
            'alignment_applied': False, 'normalization_applied': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('observed', type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.reference, args.observed)
        print(json.dumps(result, allow_nan=False))
    except (OSError, EOFError, ValueError, wave.Error) as error:
        print(f'audio-compare: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
