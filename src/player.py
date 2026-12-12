"""Live playback: Reader (speed/pitch) -> FxChain -> sound card.

A producer thread renders a few blocks ahead; the sound-card callback only copies them out
(so heavy work never runs on the audio deadline). Everything that touches the Reader/FxChain
happens on the producer thread, so the UI just posts requests.

Click-free by design: play/pause ramps the volume, and seeks / switching tape mode crossfade
from the old reader to a new one.
"""

from __future__ import annotations

import collections
import sys
import threading

import numpy as np
import sounddevice as sd

from .dsp import FxChain, Params
from .stream import Reader, song_times, topology

BLOCK = 1024
AHEAD = 4          # blocks rendered ahead (~90 ms) — also how fast slider moves are heard


def _open_output(sr: int, callback) -> sd.OutputStream:
    """The sound card. On Windows, WASAPI: low lag, and Windows resamples if the song's rate
    differs from the speakers' (44.1 vs 48 kHz). The older default (MME) adds a lot of delay."""
    opts = dict(samplerate=sr, channels=2, dtype="float32", blocksize=BLOCK, latency=0.15, callback=callback)
    if sys.platform == "win32":
        try:
            api = next(a for a in sd.query_hostapis() if "WASAPI" in a["name"])
            return sd.OutputStream(
                device=api["default_output_device"], extra_settings=sd.WasapiSettings(auto_convert=True), **opts,
            )
        except (StopIteration, sd.PortAudioError, ValueError):
            pass                                    # no WASAPI device: use the system default
    return sd.OutputStream(**opts)


class Player:
    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._queue: collections.deque = collections.deque()
        self._audio: np.ndarray | None = None
        self._sr = 44100
        self._reader: Reader | None = None
        self._fx: FxChain | None = None
        self._stream: sd.OutputStream | None = None

        self._params = Params()
        self._pending_seek: float | None = None   # source frame
        self._playing = False
        self._gain = 0.0                           # callback-side ramp
        self._position = 0.0                       # source frame being heard
        self.ended = False                         # set when playback reaches the end
        self.underruns = 0

        self._running = True
        self._thread = threading.Thread(target=self._produce, name="slowverb-render", daemon=True)
        self._thread.start()

    # --- UI-facing API ---------------------------------------------------------------------
    def load(self, audio: np.ndarray, sr: int) -> None:
        with self._cond:
            self._playing = False
            self._gain = 0.0
            self._queue.clear()
            self._audio = audio
            self._sr = sr
            self._reader = Reader(audio, sr, self._params, 0)
            self._fx = FxChain(sr, self._params)
            self._pending_seek = None
            self._position = 0.0
            self.ended = False
        self._ensure_stream(sr)

    def set_params(self, p: Params) -> None:
        with self._cond:
            self._params = p
            self._cond.notify()

    def play(self) -> None:
        with self._cond:
            if self._audio is None:
                return
            if self.ended or (self._reader is not None and self._reader.done and not self._queue):
                self._pending_seek = 0.0
            self.ended = False
            self._playing = True
            self._cond.notify()

    def pause(self) -> None:
        with self._cond:
            self._playing = False

    def toggle(self) -> None:
        self.pause() if self._playing else self.play()

    def seek(self, fraction: float) -> None:
        with self._cond:
            if self._audio is None:
                return
            target = float(np.clip(fraction, 0, 1)) * self._audio.shape[1]
            self.ended = False
            if self._playing:
                self._pending_seek = target
            else:                                   # silent: just jump
                self._queue.clear()
                self._reader = Reader(self._audio, self._sr, self._params, target)
                self._pending_seek = None
            self._position = target
            self._cond.notify()

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def fraction(self) -> float:
        if self._audio is None or self._audio.shape[1] == 0:
            return 0.0
        return self._position / self._audio.shape[1]

    @property
    def source_seconds(self) -> float:
        return 0.0 if self._audio is None else self._audio.shape[1] / self._sr

    @property
    def position_seconds(self) -> float:
        return self._position / self._sr

    def close(self) -> None:
        with self._cond:
            self._running = False
            self._cond.notify()
        self._thread.join(timeout=1)
        if self._stream is not None:
            self._stream.close()
            self._stream = None

    # --- producer thread -------------------------------------------------------------------
    def _wanted(self) -> bool:
        return (
            self._reader is not None
            and (self._playing or self._pending_seek is not None)
            and len(self._queue) < AHEAD
            and not (self._reader.done and self._pending_seek is None)
        )

    def _produce(self) -> None:
        while True:
            with self._cond:
                while self._running and not self._wanted():
                    self._cond.wait(0.02)
                if not self._running:
                    return
                reader, fx, p = self._reader, self._fx, self._params
                seek, self._pending_seek = self._pending_seek, None
                audio, sr = self._audio, self._sr
                started = reader

            fx.params = p
            if seek is None and topology(p) != reader.topology:
                seek = reader.position              # tape mode toggled etc.: rebuild in place
            if seek is not None:
                new = Reader(audio, sr, p, seek)
                old_block = reader.pull(BLOCK)
                start = new.position
                new_block = new.pull(BLOCK)
                ramp = np.linspace(0, 1, BLOCK, dtype=np.float32)
                block = old_block * (1 - ramp) + new_block * ramp
                reader = new
            else:
                reader.set_params(p)
                start = reader.position
                block = reader.pull(BLOCK)
            pos = reader.position
            out = fx.process(block, song_times(start, pos, BLOCK, sr) if p.moments else None)

            with self._cond:
                if self._reader is started:         # UI didn't load/jump meanwhile
                    self._reader = reader
                    self._queue.append((out, pos, reader.done))

    # --- sound card ------------------------------------------------------------------------
    def _ensure_stream(self, sr: int) -> None:
        if self._stream is not None and int(self._stream.samplerate) == sr:
            return
        if self._stream is not None:
            self._stream.close()
        self._stream = _open_output(sr, self._callback)
        self._stream.start()

    def _callback(self, outdata, frames, time_info, status) -> None:  # noqa: ARG002
        target = 1.0 if self._playing else 0.0
        if self._gain == 0.0 and target == 0.0:
            outdata.fill(0.0)
            return
        try:
            block, pos, done = self._queue.popleft()
        except IndexError:
            outdata.fill(0.0)
            self.underruns += 1
            return
        if frames != BLOCK:   # shouldn't happen with a fixed blocksize; stay safe
            block = np.resize(block, (2, frames))
        if self._gain != target:
            ramp = np.linspace(self._gain, target, frames, dtype=np.float32)
            outdata[:] = (block * ramp).T
            self._gain = target
        else:
            outdata[:] = block.T
        self._position = pos
        if done:
            self._playing = False
            self._gain = 0.0
            self.ended = True
            self._position = 0.0
