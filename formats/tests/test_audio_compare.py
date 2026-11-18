import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

SCRIPT = Path(__file__).resolve().parents[1] / 'audio_compare.py'
SCRATCH = Path(tempfile.gettempdir())


class AudioCompareTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='w6-audio-test-', dir=SCRATCH)
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        self.signal = np.zeros(4096, dtype=np.int16)
        self.signal[512:1536] = np.random.default_rng(14).integers(-8000, 8001, 1024, dtype=np.int16)

    def wav(self, name, signal, rate=48000):
        path = self.root / name
        channels = 1 if signal.ndim == 1 else signal.shape[1]
        with wave.open(str(path), 'wb') as output:
            output.setnchannels(channels)
            output.setsampwidth(2)
            output.setframerate(rate)
            output.writeframes(signal.astype('<i2').tobytes())
        return path

    def invoke(self, reference, observed):
        return subprocess.run([sys.executable, '-B', str(SCRIPT), str(reference), str(observed)], capture_output=True, text=True)

    def measure(self, reference, observed):
        process = self.invoke(reference, observed)
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def test_gain_and_delay_are_detected_without_hiding_raw_error(self):
        target = np.zeros_like(self.signal)
        target[768:] = (self.signal[:-768].astype(np.int32) // 2).astype(np.int16)
        result = self.measure(self.wav('reference.wav', self.signal), self.wav('observed.wav', target))
        self.assertEqual(result['lag_frames'], 768)
        self.assertAlmostEqual(result['lag_ms'], 16.0, places=6)
        self.assertAlmostEqual(result['level_delta_db'][0], -6.0206, delta=0.002)
        self.assertGreater(result['correlation'], 0.999)
        self.assertGreater(result['raw_error_rms_dbfs'][0], -30)
        self.assertAlmostEqual(result['spectral_magnitude_relative_l2'][0], 0.5, delta=0.002)

    def test_polarity_error_is_not_hidden_by_spectral_magnitude(self):
        result = self.measure(self.wav('reference.wav', self.signal), self.wav('observed.wav', -self.signal))
        self.assertEqual(result['lag_frames'], 0)
        self.assertAlmostEqual(result['correlation'], -1.0, places=6)
        self.assertAlmostEqual(result['raw_error_rms_dbfs'][0] - result['reference']['rms_dbfs'][0], 6.0206, delta=0.001)
        self.assertAlmostEqual(result['spectral_magnitude_relative_l2'][0], 0.0, places=9)

    def test_antiphase_stereo_does_not_cancel_timing_measurement(self):
        stereo = np.column_stack([self.signal, -self.signal])
        target = np.zeros_like(stereo)
        target[256:] = stereo[:-256]
        result = self.measure(self.wav('reference.wav', stereo), self.wav('observed.wav', target))
        self.assertEqual(result['lag_frames'], 256)
        self.assertGreater(result['correlation'], 0.999)
        self.assertGreater(result['reference']['rms_dbfs'][0], -30)
        self.assertEqual(len(result['level_delta_db']), 2)

    def test_silence_has_no_invented_timing_or_spectral_match(self):
        silence = np.zeros_like(self.signal)
        result = self.measure(self.wav('reference.wav', silence), self.wav('observed.wav', silence))
        self.assertIsNone(result['lag_frames'])
        self.assertIsNone(result['correlation'])
        self.assertIsNone(result['spectral_magnitude_relative_l2'][0])
        self.assertIsNone(result['reference']['rms_dbfs'][0])

    def test_mismatched_shapes_refuse_instead_of_resampling_or_cropping(self):
        reference = self.wav('reference.wav', self.signal)
        for name, values, rate in [('rate.wav', self.signal, 44100),
                                   ('length.wav', self.signal[:-1], 48000),
                                   ('channels.wav', np.column_stack([self.signal, self.signal]), 48000)]:
            with self.subTest(name=name):
                process = self.invoke(reference, self.wav(name, values, rate))
                self.assertNotEqual(process.returncode, 0)
                self.assertEqual(process.stdout, '')

    def test_truncated_pcm_refuses_instead_of_silently_shortening_capture(self):
        reference = self.wav('reference.wav', self.signal)
        broken = self.wav('broken.wav', self.signal)
        broken.write_bytes(broken.read_bytes()[:-2])
        process = self.invoke(reference, broken)
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(process.stdout, '')


if __name__ == '__main__':
    unittest.main()
