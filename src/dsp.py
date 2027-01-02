"""The effect chain — block-based, with state kept between blocks.

    headroom -> bass low-shelf -> underwater low-pass -> telephone band-pass + grit -> reverb
    -> 8D pan -> lookahead limiter

Audio is float32, shaped (2, frames). The chain keeps state between blocks, so it can run
live (one block per audio callback) or offline (export) and sound identical.

Gain staging: songs are mastered to ~0 dBFS, so any boost pushes peaks past full scale. The
input is first turned down by about two thirds of what bass/reverb add, and the limiter sees to
the rest: on most songs it does nothing, on a loud master it takes off up to ~5 dB. Leaving all
of the room (as up to 0.14.1) never met the limiter, but made the presets 5-10 dB quieter than the
song. Leaving none chops loud bass: clearly audible distortion. Saving does leave all of it
(`roomy`), and gets full loudness back with a plain gain (see audio_io.render).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from pedalboard import Reverb

from .biquads import sosfilt

MAX_BASS_DB = 15.0
BASS_HZ = 150.0
UNDERWATER_HZ = 500.0
TEL_LOW_HZ = 400.0
TEL_HIGH_HZ = 3400.0
TEL_DRIVE = 2.512           # +8 dB of grit
EIGHT_D_RATE_HZ = 0.15
SMOOTH_SECONDS = 0.03       # toggles / levels glide instead of clicking
REVERB_HEADROOM_DB = 6.0
STRETCH_HEADROOM_DB = 2.0   # Rubber Band / resampling can raise peaks a little
LIVE_ROOM = 0.65            # how much of that room is left while playing (the phone has the same number)
CEILING = 0.97
BUTTERWORTH_Q = 1 / math.sqrt(2)


@dataclass(frozen=True)
class Effect:
    """An effect that can be switched on for the whole song or dropped on a stretch of it."""

    key: str        # attribute name on Params, and the id stored in a Moment
    label: str
    color: str      # shown on the timeline


# Add new droppable effects here (and give them a mix in FxChain.process).
EFFECTS: dict[str, Effect] = {
    "underwater": Effect("underwater", "Underwater", "#5aa9ff"),
    "telephone": Effect("telephone", "Telephone", "#ffb35c"),
    "eightd": Effect("eightd", "8D Audio", "#6fe3a5"),
}

DEFAULT_FADE = 0.4


@dataclass(frozen=True)
class Moment:
    """An effect on part of the song. Times are in *song* seconds (before slowing down), so a
    moment stays on the same bit of music when the speed changes."""

    effect: str
    start: float
    end: float
    fade: float = DEFAULT_FADE   # seconds to fade in and out, inside [start, end]

    def envelope(self, t: np.ndarray) -> np.ndarray:
        f = max(self.fade, 0.005)
        return np.clip(np.minimum((t - self.start) / f, (self.end - t) / f), 0.0, 1.0)


@dataclass(frozen=True)
class Params:
    """Everything the user can change."""

    speed: float = 1.0          # 0.75 = "slowed"
    pitch: float = 0.0          # semitones, independent of speed
    keep_pitch: bool = True     # False = vinyl/tape style: slower also sounds deeper
    reverb: float = 0.0         # 0..1
    bass: float = 0.0           # 0..1 -> 0..MAX_BASS_DB

    # Whole-song effects
    underwater: bool = False
    telephone: bool = False
    eightd: bool = False

    # Effects on parts of the song
    moments: tuple[Moment, ...] = ()

    @property
    def bass_db(self) -> float:
        return self.bass * MAX_BASS_DB

    def same_sound(self, other: "Params") -> bool:
        """Equal ignoring keep_pitch and moments (used to highlight the matching preset)."""
        def norm(p: "Params") -> "Params":
            return replace(p, keep_pitch=True, moments=())
        return norm(self) == norm(other)


PRESETS: dict[str, Params] = {
    "Slowed + Reverb": Params(speed=0.85, reverb=0.40, bass=4 / 15),
    "Deep Slowed": Params(speed=0.75, reverb=0.35, bass=0.67),
    "Nightcore": Params(speed=1.30, pitch=5.0),
    "8D Slowed": Params(speed=0.85, reverb=0.35, bass=4 / 15, eightd=True),
    "Underwater": Params(speed=0.85, reverb=0.30, bass=0.33, underwater=True),
}


# --- RBJ cookbook biquads, as "sos" rows [b0 b1 b2 a0 a1 a2] (normalised) ---------------
def _sos(b0, b1, b2, a0, a1, a2) -> np.ndarray:
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])


def low_shelf(sr: int, freq: float, gain_db: float) -> np.ndarray:
    """Slope S = 1. At 0 dB this is an exact passthrough."""
    a = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * freq / sr
    cw = math.cos(w0)
    s = 2 * math.sqrt(a) * (math.sin(w0) / 2 * math.sqrt(2))
    return _sos(
        a * ((a + 1) - (a - 1) * cw + s),
        2 * a * ((a - 1) - (a + 1) * cw),
        a * ((a + 1) - (a - 1) * cw - s),
        (a + 1) + (a - 1) * cw + s,
        -2 * ((a - 1) + (a + 1) * cw),
        (a + 1) + (a - 1) * cw - s,
    )


def lowpass(sr: int, freq: float, q: float = BUTTERWORTH_Q) -> np.ndarray:
    w0 = 2 * math.pi * freq / sr
    cw, alpha = math.cos(w0), math.sin(w0) / (2 * q)
    return _sos((1 - cw) / 2, 1 - cw, (1 - cw) / 2, 1 + alpha, -2 * cw, 1 - alpha)


def highpass(sr: int, freq: float, q: float = BUTTERWORTH_Q) -> np.ndarray:
    w0 = 2 * math.pi * freq / sr
    cw, alpha = math.cos(w0), math.sin(w0) / (2 * q)
    return _sos((1 + cw) / 2, -(1 + cw), (1 + cw) / 2, 1 + alpha, -2 * cw, 1 - alpha)


class _Filter:
    """Stateful stereo biquad cascade."""

    def __init__(self, sos: np.ndarray) -> None:
        self.sos = sos
        self.zi = np.zeros((2, len(sos), 2))

    def __call__(self, x: np.ndarray) -> np.ndarray:
        y, self.zi = sosfilt(self.sos, x, self.zi)
        return y


def _glide(value: float, target: float, k: float, n: int) -> np.ndarray:
    """One-pole smoothing toward a constant target, evaluated for n samples at once."""
    if value == target:                             # nearly always: nothing is changing
        return np.full(n, target, np.float64)
    decay = (1 - k) ** np.arange(1, n + 1)
    return target + (value - target) * decay


class LookaheadLimiter:
    """Stereo peak limiter with lookahead.

    Required gain -> sliding minimum over L+1 samples ("hold") -> L-sample box average -> applied
    to the audio delayed by L. Every value in the box window is <= the gain a peak needs when it
    leaves the delay line, so the ceiling is guaranteed while the gain only moves in ramps (no
    chopping of bass waveforms). A slow exponential release follows.
    """

    def __init__(self, sr: int, ceiling: float = CEILING, lookahead_s=0.005, release_s=0.2):
        self.ceiling = ceiling
        self.lookahead = max(1, int(sr * lookahead_s))
        L = self.lookahead
        self._req_hist = np.ones(L, np.float32)       # last L required gains
        self._held_hist = np.ones(L - 1, np.float32)   # last L-1 held gains
        self._delay = np.zeros((2, L), np.float32)
        self._env = 1.0
        self._calm = True                              # nothing loud in either of those histories
        self._release_k = 1 - math.exp(-1 / (release_s * sr))

    def __call__(self, x: np.ndarray) -> np.ndarray:
        L = self.lookahead
        n = x.shape[1]
        if self._calm and self._env >= 1.0 and x.max() <= self.ceiling and -x.min() <= self.ceiling:
            delayed = np.concatenate([self._delay, x], axis=1)       # the usual case, thanks to the headroom
            self._delay = delayed[:, n:]
            return np.ascontiguousarray(delayed[:, :n])
        peak = np.abs(x).max(axis=0)
        req = np.where(peak > self.ceiling, self.ceiling / np.maximum(peak, 1e-12), 1.0)
        req = req.astype(np.float32)

        ext = np.concatenate([self._req_hist, req])
        held = sliding_window_view(ext, L + 1).min(axis=1)
        self._req_hist = ext[-L:]

        ext2 = np.concatenate([self._held_hist, held])
        smooth = sliding_window_view(ext2, L).mean(axis=1)
        self._held_hist = ext2[-(L - 1):] if L > 1 else self._held_hist
        self._calm = bool(self._req_hist.min() >= 1.0 and (L == 1 or self._held_hist.min() >= 1.0))

        delayed = np.concatenate([self._delay, x], axis=1)
        out, self._delay = delayed[:, :n], delayed[:, n:]

        if self._env >= 1.0 and smooth.min() >= 1.0:
            return np.ascontiguousarray(out)       # fast path: nothing to limit
        env = np.empty(n, np.float32)
        e, k = self._env, self._release_k
        for i, s in enumerate(smooth.tolist()):
            e = s if s < e else e + (s - e) * k
            env[i] = e
        self._env = 1.0 if e > 0.999999 else e     # snap back so the fast path resumes
        return out * env


class FxChain:
    """The live/offline effect chain. Set `params` any time; changes glide in over ~30 ms."""

    def __init__(self, sr: int, params: Params | None = None, roomy: bool = False) -> None:
        self.sr = sr
        self._room = 1.0 if roomy else LIVE_ROOM
        self.params = params or Params()
        self._bass_db = 0.0
        self._bass = _Filter(low_shelf(sr, BASS_HZ, 0.0))
        self._underwater = _Filter(np.vstack([lowpass(sr, UNDERWATER_HZ)] * 2))
        self._telephone = _Filter(np.vstack([highpass(sr, TEL_LOW_HZ), lowpass(sr, TEL_HIGH_HZ)]))
        # JUCE Freeverb. JUCE scales dry x2 and wet x3, so
        # dry_level 0.5 = unity dry, wet_level r*0.5 = r*1.5 wet.
        self._reverb = Reverb(room_size=0.7, damping=0.5, wet_level=0.0, dry_level=0.5, width=1.0)
        self.limiter = LookaheadLimiter(sr)
        self._k = 1 - math.exp(-1 / (SMOOTH_SECONDS * sr))
        self._lfo_step = 2 * math.pi * EIGHT_D_RATE_HZ / sr
        self._lfo_phase = 0.0
        self._uw = self._tel = self._pan = 0.0
        self._pre = self._headroom(self.params)

    @property
    def latency(self) -> int:
        return self.limiter.lookahead

    def _headroom(self, p: Params) -> float:
        stretched = abs(p.speed - 1) > 1e-4 or abs(p.pitch) > 1e-4
        db = p.bass_db + p.reverb * REVERB_HEADROOM_DB + (STRETCH_HEADROOM_DB if stretched else 0)
        return 10 ** (-db * self._room / 20)

    def _mix(self, key: str, glided: np.ndarray, t: np.ndarray | None) -> np.ndarray:
        """Whole-song toggle (glided) combined with any moments of this effect covering t."""
        if t is None:
            return glided
        mix = glided
        for m in self.params.moments:
            if m.effect == key and t[-1] >= m.start and t[0] <= m.end:
                mix = np.maximum(mix, m.envelope(t))
        return mix

    def process(self, x: np.ndarray, t: np.ndarray | None = None) -> np.ndarray:
        """x: float32 (2, n) -> float32 (2, n), delayed by `latency` frames.

        t: song time in seconds for each sample (needed for moments; None ignores them).
        """
        p = self.params
        n = x.shape[1]
        if n == 0:
            return x
        k = self._k

        if p.bass_db != self._bass_db:
            self._bass.sos = low_shelf(self.sr, BASS_HZ, p.bass_db)
            self._bass_db = p.bass_db

        pre = _glide(self._pre, self._headroom(p), k, n)
        self._pre = float(pre[-1])
        y = self._bass(x * pre)

        uw = _glide(self._uw, float(p.underwater), k, n)
        self._uw = float(uw[-1])
        uw = self._mix("underwater", uw, t)
        y = y + (self._underwater(y) - y) * uw          # filters always run: no click on toggle

        tel = _glide(self._tel, float(p.telephone), k, n)
        self._tel = float(tel[-1])
        tel = self._mix("telephone", tel, t)
        y = y + (np.tanh(self._telephone(y) * TEL_DRIVE) - y) * tel

        self._reverb.wet_level = p.reverb * 0.5       # JUCE glides this internally
        y = self._reverb.process(y.astype(np.float32), self.sr, reset=False)

        turned = self._lfo_phase
        self._lfo_phase = float((turned + self._lfo_step * n) % (2 * math.pi))
        pan = _glide(self._pan, float(p.eightd), k, n)
        self._pan = float(pan[-1])
        pan = self._mix("eightd", pan, t)
        if pan.max() > 1e-4:
            lfo = np.sin(turned + self._lfo_step * np.arange(1, n + 1))
            gl = np.sqrt(0.5 * (1 - lfo))
            gr = np.sqrt(0.5 * (1 + lfo))
            y = y * np.stack([1 + (gl - 1) * pan, 1 + (gr - 1) * pan])

        return self.limiter(y.astype(np.float32)).astype(np.float32)
