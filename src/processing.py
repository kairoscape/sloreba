"""Audio loading, the effect chain, and export.

Internal audio convention: float32 NumPy arrays shaped (num_channels, num_samples),
which is exactly what ``pedalboard`` and its AudioFile reader/writer use. The player
transposes to (num_samples, num_channels) at the last moment for sounddevice.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from pedalboard import (
    Distortion,
    HighpassFilter,
    LowpassFilter,
    LowShelfFilter,
    Pedalboard,
    Reverb,
    time_stretch,
)
from pedalboard.io import AudioFile


@dataclass
class Params:
    """Effect settings driven by the UI sliders."""

    speed: float = 1.0        # playback speed multiplier (0.5 = half speed / "slowed")
    pitch: float = 0.0        # pitch shift in semitones (independent of speed)
    reverb: float = 0.0       # wet amount, 0.0 .. 1.0
    bass: float = 0.0         # low-shelf boost in dB (0 .. ~15)

    # Stackable character effects (toggles)
    underwater: bool = False  # muffled low-pass ("underwater / next room")
    telephone: bool = False   # band-limited + gritty ("old phone")
    eightd: bool = False       # rotating stereo auto-pan ("8D audio")

    def is_identity(self) -> bool:
        return (
            abs(self.speed - 1.0) < 1e-3
            and abs(self.pitch) < 1e-3
            and self.reverb < 1e-3
            and self.bass < 1e-3
            and not (self.underwater or self.telephone or self.eightd)
        )


# --- Presets -----------------------------------------------------------------
PRESETS: dict[str, Params] = {
    "Slowed + Reverb": Params(speed=0.85, pitch=0.0, reverb=0.40, bass=4.0),
    "Nightcore": Params(speed=1.30, pitch=5.0, reverb=0.0, bass=0.0),
}


def load_audio(path: str) -> tuple[np.ndarray, int]:
    """Read any common audio file -> (float32 array (channels, samples), samplerate)."""
    with AudioFile(path) as f:
        samples = f.read(f.frames)          # shape: (channels, samples), float32
        samplerate = int(f.samplerate)
    if samples.ndim == 1:
        samples = samples[np.newaxis, :]
    return samples.astype(np.float32), samplerate


def process(source: np.ndarray, samplerate: int, p: Params) -> np.ndarray:
    """Apply the full effect chain.

    Args:
        source: (channels, samples) float32 — the ORIGINAL, unprocessed audio.
        samplerate: sample rate in Hz.
        p: effect parameters.

    Returns:
        (channels, samples) float32 processed audio.
    """
    audio = source

    # 1) Speed + pitch together via a single high-quality time-stretch pass.
    #    pedalboard's stretch_factor behaves as a SPEED/tempo multiplier:
    #    0.75 -> 0.75x speed (longer/slower), 1.3 -> faster/shorter. So it equals speed.
    if abs(p.speed - 1.0) > 1e-3 or abs(p.pitch) > 1e-3:
        audio = time_stretch(
            audio,
            samplerate,
            stretch_factor=p.speed,
            pitch_shift_in_semitones=p.pitch,
        )

    # 2) Character filters + reverb, built conditionally.
    chain = [LowShelfFilter(cutoff_frequency_hz=150.0, gain_db=p.bass)]
    if p.underwater:
        # Muffled "underwater / another room" sound: steep low-pass.
        chain.append(LowpassFilter(cutoff_frequency_hz=500.0))
    if p.telephone:
        # Thin, band-limited "old phone" sound plus a touch of grit.
        chain.append(HighpassFilter(cutoff_frequency_hz=400.0))
        chain.append(LowpassFilter(cutoff_frequency_hz=3400.0))
        chain.append(Distortion(drive_db=8.0))
    chain.append(
        Reverb(
            room_size=0.6,
            damping=0.5,
            wet_level=float(p.reverb),
            dry_level=1.0,
            width=1.0,
        )
    )
    audio = Pedalboard(chain)(audio, samplerate)

    # 3) 8D audio: slow equal-power auto-pan (last, and needs stereo).
    if p.eightd:
        audio = _autopan(audio, samplerate)

    # 4) Safety: prevent clipping if an effect (e.g. distortion) pushed past 0 dBFS.
    peak = float(np.abs(audio).max())
    if peak > 1.0:
        audio = audio / peak

    return np.ascontiguousarray(audio, dtype=np.float32)


def _autopan(audio: np.ndarray, samplerate: int, rate_hz: float = 0.15) -> np.ndarray:
    """Rotate the stereo image with a slow LFO for an '8D' effect.

    Uses an equal-power pan law so perceived loudness stays constant as the
    sound sweeps left<->right. Mono input is first duplicated to stereo.
    """
    if audio.shape[0] == 1:
        audio = np.repeat(audio, 2, axis=0)
    n = audio.shape[1]
    t = np.arange(n, dtype=np.float32) / samplerate
    lfo = np.sin(2.0 * np.pi * rate_hz * t)          # -1 .. 1
    left = np.sqrt(0.5 * (1.0 - lfo)).astype(np.float32)
    right = np.sqrt(0.5 * (1.0 + lfo)).astype(np.float32)
    return np.stack([audio[0] * left, audio[1] * right])


def export_audio(audio_ch_first: np.ndarray, samplerate: int, path: str) -> None:
    """Write processed audio (channels, samples) to WAV/MP3/FLAC by extension."""
    num_channels = audio_ch_first.shape[0]
    with AudioFile(path, "w", samplerate=samplerate, num_channels=num_channels) as f:
        f.write(audio_ch_first)
