"""A small seekable audio player built on a persistent sounddevice output stream.

The stream runs continuously; a `playing` flag decides whether it emits audio or
silence. Swapping the buffer (after a re-render) preserves the playback position as
a fraction of the track so the playhead does not jump around when you tweak effects.
"""

from __future__ import annotations

import threading

import numpy as np
import sounddevice as sd


class Player:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._audio: np.ndarray | None = None   # (samples, channels) float32
        self._sr: int = 44100
        self._pos: int = 0
        self._playing: bool = False
        self._stream: sd.OutputStream | None = None

    # --- buffer management ---------------------------------------------------
    def set_audio(self, audio_ch_first: np.ndarray, samplerate: int) -> None:
        """Load/replace the buffer. `audio_ch_first` is (channels, samples)."""
        audio = np.ascontiguousarray(audio_ch_first.T, dtype=np.float32)  # -> (samples, channels)
        with self._lock:
            old_len = 0 if self._audio is None else len(self._audio)
            frac = (self._pos / old_len) if old_len else 0.0
            self._audio = audio
            self._sr = samplerate
            self._pos = int(frac * len(audio))
        self._ensure_stream(audio.shape[1], samplerate)

    def _ensure_stream(self, channels: int, samplerate: int) -> None:
        if (
            self._stream is not None
            and self._stream.channels == channels
            and int(self._stream.samplerate) == samplerate
        ):
            return
        if self._stream is not None:
            self._stream.close()
        self._stream = sd.OutputStream(
            samplerate=samplerate,
            channels=channels,
            dtype="float32",
            blocksize=1024,
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, outdata, frames, time_info, status) -> None:  # noqa: ARG002
        with self._lock:
            if self._audio is None or not self._playing:
                outdata.fill(0.0)
                return
            end = self._pos + frames
            chunk = self._audio[self._pos:end]
            n = len(chunk)
            outdata[:n] = chunk
            if n < frames:
                outdata[n:] = 0.0
                self._playing = False          # reached the end
            self._pos = min(end, len(self._audio))

    # --- transport -----------------------------------------------------------
    def play(self) -> None:
        with self._lock:
            if self._audio is None:
                return
            if self._pos >= len(self._audio):
                self._pos = 0
            self._playing = True

    def pause(self) -> None:
        with self._lock:
            self._playing = False

    def toggle(self) -> None:
        with self._lock:
            self._playing = not self._playing and self._audio is not None

    def seek_fraction(self, frac: float) -> None:
        with self._lock:
            if self._audio is not None:
                self._pos = int(np.clip(frac, 0.0, 1.0) * len(self._audio))

    # --- state queries -------------------------------------------------------
    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def duration(self) -> float:
        with self._lock:
            if self._audio is None:
                return 0.0
            return len(self._audio) / self._sr

    @property
    def position(self) -> float:
        with self._lock:
            if self._audio is None:
                return 0.0
            return self._pos / self._sr

    @property
    def fraction(self) -> float:
        with self._lock:
            if self._audio is None or len(self._audio) == 0:
                return 0.0
            return self._pos / len(self._audio)

    def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None
