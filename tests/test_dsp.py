"""Engine tests: effect chain, speed and pitch, moments, export.

Run:  .venv/bin/python -m unittest discover -s tests
"""

from __future__ import annotations

import math
import unittest
from dataclasses import replace

import numpy as np

from src.audio_io import EXPORT_PEAK, export_name, render
from src.biquads import sosfilt
from src.dsp import CEILING, PRESETS, FxChain, Moment, Params, lowpass
from src.stream import Reader

SR = 44100


def run_fx(p: Params, x: np.ndarray, block: int = 1024) -> np.ndarray:
    """Through the chain in blocks, with the limiter's lookahead delay removed."""
    fx = FxChain(SR, p)
    out = np.concatenate([fx.process(x[:, i:i + block]) for i in range(0, x.shape[1], block)], axis=1)
    return out[:, fx.latency:]


def sine(freq: float, amp: float, seconds: float) -> np.ndarray:
    t = np.arange(int(SR * seconds)) / SR
    s = (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    return np.stack([s, s])


def rms(x: np.ndarray, skip: float = 0.3) -> float:
    return float(np.sqrt(np.mean(x[0, int(SR * skip):] ** 2)))


def pull_all(r: Reader, block: int = 1024) -> np.ndarray:
    out = []
    while not r.done:
        out.append(r.pull(block))
    y = np.concatenate(out, axis=1)
    nz = np.nonzero(np.abs(y).max(axis=0) > 1e-4)[0]
    return y[:, : nz[-1] + 1]


def dominant_hz(x: np.ndarray) -> float:
    seg = x[0, SR // 2: SR // 2 + SR]
    spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    return float(np.argmax(spec) * SR / len(seg))


class FilterTest(unittest.TestCase):
    def test_same_as_the_difference_equation(self):
        rng = np.random.default_rng(1)
        x = rng.normal(size=(2, 700)).astype(np.float32)
        sos = np.array([[0.5, 0.2, 0.1, 1, -0.9, 0.3], [1.1, -1.9, 0.9, 1, -1.7, 0.8]])
        want = x.astype(np.float64)
        for b0, b1, b2, _, a1, a2 in sos:
            padded = np.pad(want, ((0, 0), (2, 0)))
            y = np.zeros_like(padded)
            for i in range(2, y.shape[1]):
                y[:, i] = (b0 * padded[:, i] + b1 * padded[:, i - 1] + b2 * padded[:, i - 2]
                           - a1 * y[:, i - 1] - a2 * y[:, i - 2])
            want = y[:, 2:]
        got, state = [], np.zeros((2, 2, 2))
        for i in range(0, 700, 333):                         # the state carries on between blocks
            y, state = sosfilt(sos, x[:, i:i + 333], state)
            got.append(y)
        np.testing.assert_allclose(np.concatenate(got, axis=1), want, rtol=1e-9, atol=1e-12)

    def test_wrong_shapes_are_refused(self):
        with self.assertRaises(ValueError):
            sosfilt(np.zeros((1, 6)), np.zeros((2, 8)), np.zeros((2, 2, 2)))


class FxChainTest(unittest.TestCase):
    def test_defaults_are_transparent(self):
        x = sine(440, 0.5, 1.0)
        y = run_fx(Params(), x)
        self.assertLess(np.abs(y - x[:, : y.shape[1]]).max(), 1e-4)

    def test_bass_boost_raises_lows_relative_to_highs(self):
        def tilt(p):
            return rms(run_fx(p, sine(60, 0.3, 1.5))) / rms(run_fx(p, sine(5000, 0.3, 1.5)))

        db = 20 * math.log10(tilt(Params(bass=1)) / tilt(Params()))
        self.assertGreater(db, 12)

    def test_max_bass_on_full_scale_bass_is_not_distorted(self):
        # The bug heard on Bluetooth: a loud master + big bass boost got chopped by the limiter. It may
        # turn the tone down, but it has to stay a tone: everything else is distortion.
        y = run_fx(Params(bass=1, reverb=0.35), sine(60, 0.99, 2.5))[0, SR:]
        t = np.arange(len(y)) / SR
        basis = np.stack([np.sin(2 * np.pi * 60 * t), np.cos(2 * np.pi * 60 * t)], axis=1)
        tone = basis @ np.linalg.lstsq(basis, y, rcond=None)[0]
        self.assertGreater(10 * math.log10(np.sum(tone ** 2) / np.sum((y - tone) ** 2)), 30)

    def test_the_presets_are_not_much_quieter_than_the_song(self):
        rng = np.random.default_rng(1)
        x = np.stack([sosfilt(lowpass(SR, 2000), rng.normal(size=(1, SR * 3)), np.zeros((1, 1, 2)))[0][0]] * 2)
        x = (x / np.abs(x).max() * 0.9).astype(np.float32)
        for name, p in PRESETS.items():
            p = replace(p, speed=1, pitch=0, underwater=False, eightd=False)
            quieter = 20 * math.log10(rms(x) / rms(run_fx(p, x)))
            self.assertLess(quieter, 6, name)                   # Deep Slowed used to be 9.4 dB quieter

    def test_underwater_cuts_highs(self):
        x = sine(5000, 0.5, 1.0)
        self.assertLess(rms(run_fx(Params(underwater=True), x)) / rms(run_fx(Params(), x)), 0.05)

    def test_reverb_leaves_a_tail(self):
        x = np.zeros((2, SR), np.float32)
        x[:, :2205] = 0.6
        self.assertGreater(rms(run_fx(Params(reverb=1), x)), 3e-4)

    def test_everything_maxed_stays_bounded_and_alive(self):
        rng = np.random.default_rng(1)
        x = rng.uniform(-0.92, 0.92, (2, SR * 2)).astype(np.float32)
        p = Params(reverb=1, bass=1, underwater=True, telephone=True, eightd=True)
        y = run_fx(p, x)
        self.assertLessEqual(np.abs(y).max(), CEILING + 1e-5)
        self.assertGreater(rms(y), 3e-3)
        self.assertTrue(np.isfinite(y).all())


class ReaderTest(unittest.TestCase):
    def test_identity_is_bit_exact(self):
        x = sine(440, 0.5, 1.0)
        y = pull_all(Reader(x, SR, Params()))
        np.testing.assert_array_equal(y, x[:, : y.shape[1]])
        self.assertEqual(y.shape[1], x.shape[1])

    def test_slowed_keeps_pitch_and_gets_longer(self):
        x = sine(440, 0.5, 3.0)
        y = pull_all(Reader(x, SR, Params(speed=0.8)))
        self.assertAlmostEqual(y.shape[1] / x.shape[1], 1 / 0.8, delta=0.02)
        self.assertAlmostEqual(dominant_hz(y), 440, delta=3)

    def test_tape_mode_lowers_pitch_with_speed(self):
        x = sine(440, 0.5, 3.0)
        y = pull_all(Reader(x, SR, Params(speed=0.8, keep_pitch=False)))
        self.assertAlmostEqual(y.shape[1] / x.shape[1], 1 / 0.8, delta=0.01)
        self.assertAlmostEqual(dominant_hz(y), 352, delta=3)

    def test_tape_resampler_is_clean(self):
        # A pure tone read at 0.85x must stay a pure tone: everything else is resampler noise.
        x = sine(1000, 0.5, 2.0)
        y = pull_all(Reader(x, SR, Params(speed=0.85, keep_pitch=False)))[:, SR // 4: -SR // 4]
        t = np.arange(y.shape[1]) / SR
        basis = np.stack([np.sin(2 * np.pi * 850 * t), np.cos(2 * np.pi * 850 * t)], axis=1)
        coef, *_ = np.linalg.lstsq(basis, y[0], rcond=None)
        resid = y[0] - basis @ coef
        snr = 10 * math.log10(np.sum(y[0] ** 2) / np.sum(resid ** 2))
        self.assertGreater(snr, 70)

    def test_a_jump_between_two_frames_is_still_bit_exact(self):
        # A click on the waveform rarely lands on a whole frame. The rest of the song must not pay for that.
        x = np.random.default_rng(1).normal(0, 0.1, (2, SR)).astype(np.float32)
        r = Reader(x, SR, Params(), start=1000.37)
        np.testing.assert_array_equal(r.pull(4096), x[:, 1000:5096])

    def test_the_filter_table_matches_the_real_filter(self):
        rng = np.random.default_rng(2)
        x = rng.normal(0, 0.1, (2, 8000)).astype(np.float32)
        for rate in (0.5, 0.85, 1.3, 2.0):
            y = Reader(x, SR, Params(speed=rate, keep_pitch=False), start=3000).pull(512)
            t = 3000 + rate * np.arange(512)
            cutoff = 0.97 * min(1.0, 1.0 / rate)
            half = math.ceil(16 / cutoff)
            at = np.floor(t).astype(int)[:, None] + np.arange(-half + 1, half + 1)
            d = at - t[:, None]
            kern = np.sinc(cutoff * d) * (0.42 + 0.5 * np.cos(np.pi * d / half) + 0.08 * np.cos(2 * np.pi * d / half))
            kern /= kern.sum(axis=1, keepdims=True)
            want = np.einsum("cnt,nt->cn", x[:, at], kern)
            error = 20 * math.log10(np.sqrt(np.mean((y - want) ** 2) / np.mean(want ** 2)))
            self.assertLess(error, -110, f"at {rate}x")

    def test_position_tracks_source(self):
        x = sine(440, 0.5, 2.0)
        r = Reader(x, SR, Params(speed=0.5), start=SR)
        for _ in range(43):                       # ~1 s of output = ~0.5 s of source
            r.pull(1024)
        self.assertAlmostEqual(r.position / SR, 1.5, delta=0.05)


class MomentTest(unittest.TestCase):
    def test_underwater_moment_only_affects_its_part_of_the_song(self):
        # 5 kHz tone, underwater from 1.0 s to 2.0 s of the song, played at half speed:
        # the muffled stretch must land at 2.0-4.0 s of the output.
        x = sine(5000, 0.5, 3.0)
        p = Params(speed=0.5, keep_pitch=False, moments=(Moment("underwater", 1.0, 2.0, fade=0.1),))
        y = render(x, SR, p)

        def level(a, b):
            return rms(y[:, int(a * SR):int(b * SR)], skip=0)

        self.assertLess(level(2.3, 3.7) / level(0.5, 1.7), 0.05)      # muffled inside
        self.assertGreater(level(4.3, 5.5) / level(0.5, 1.7), 0.9)    # back to normal after

    def test_moment_fades_instead_of_clicking(self):
        x = sine(5000, 0.5, 2.0)
        fx = FxChain(SR, Params(moments=(Moment("underwater", 0.5, 1.5, fade=0.4),)))
        t = np.arange(x.shape[1]) / SR
        y = np.concatenate([fx.process(x[:, i:i + 1024], t[i:i + 1024]) for i in range(0, x.shape[1], 1024)], 1)
        env = np.abs(y[0]).reshape(-1, 441).max(axis=1)              # 10 ms peak envelope
        self.assertLess(np.abs(np.diff(env)).max(), 0.1)             # no sudden jumps

    def test_without_song_times_moments_are_ignored(self):
        x = sine(5000, 0.5, 1.0)
        y = run_fx(Params(moments=(Moment("underwater", 0.0, 1.0),)), x)
        self.assertAlmostEqual(rms(y) / rms(x[:, : y.shape[1]]), 1.0, places=2)

    def test_presets_ignore_moments(self):
        a = Params(speed=0.85, moments=(Moment("telephone", 1, 2),))
        self.assertTrue(a.same_sound(Params(speed=0.85)))


class ExportTest(unittest.TestCase):
    def test_render_is_loud_but_never_clips(self):
        x = sine(80, 0.99, 2.0)
        y = render(x, SR, Params(speed=0.85, reverb=0.4, bass=0.5))
        self.assertAlmostEqual(float(np.abs(y).max()), EXPORT_PEAK, places=4)
        self.assertGreater(y.shape[1], x.shape[1] / 0.85)   # slower + reverb tail

    def test_saving_never_needs_the_limiter(self):
        x, p = sine(60, 0.99, 2.0), Params(bass=1, reverb=0.35)
        a, b = render(x, SR, p), render(x / 2, SR, p)
        n = min(a.shape[1], b.shape[1])
        np.testing.assert_allclose(a[:, :n], b[:, :n], atol=2e-3)

    def test_render_is_what_the_player_plays_only_louder(self):
        # Longer than the pieces render() measures in, ending in silence that has to go.
        x = np.concatenate([sine(300, 0.3, 4.0), np.zeros((2, SR), np.float32)], axis=1)
        live = run_fx(Params(), np.pad(x, ((0, 0), (0, SR))))
        y = render(x, SR, Params())
        end = int(np.flatnonzero(np.abs(live).max(axis=0) > 10 ** (-70 / 20))[-1]) + 1
        self.assertEqual(y.shape[1], end)
        gain = EXPORT_PEAK / float(np.abs(live).max())
        np.testing.assert_allclose(y, live[:, :end] * gain, atol=1e-5)

    def test_a_damaged_sample_does_not_make_the_saved_song_too_loud(self):
        # Quiet, then loud, then a sample that isn't a number, shortly after it got loud.
        x = np.concatenate([sine(300, 0.02, 2.0), sine(300, 0.8, 2.0)], axis=1)
        x[:, int(SR * 2.5)] = np.nan
        y = render(x, SR, Params())
        self.assertAlmostEqual(float(np.nanmax(np.abs(y))), EXPORT_PEAK, places=3)

    def test_saving_silence_gives_an_empty_song(self):
        self.assertEqual(render(np.zeros((2, SR), np.float32), SR, Params()).shape, (2, 0))

    def test_export_name(self):
        name = export_name('  Mr. Brightside / live  ', Params(speed=0.85, reverb=0.4, bass=0.3))
        self.assertEqual(name, "Mr. Brightside _ live (0.85x reverb bass).mp3")
        self.assertEqual(export_name("", Params()), "audio (remix).mp3")
        self.assertEqual(export_name("a", Params(moments=(Moment("eightd", 1, 2),))), "a (8D).mp3")


if __name__ == "__main__":
    unittest.main()
