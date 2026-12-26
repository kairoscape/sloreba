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
import time
import traceback

import numpy as np
from . import default_device, linux
from .dsp import FxChain, Params
from .stream import Reader, song_times, topology

BLOCK = 1024
LOOK_EVERY = 1.0    # seconds between checks whether the system switched to other speakers
SILENT_FOR = 1.5    # seconds without a call from the sound card before it counts as gone
REST_AFTER = 60.0   # seconds of silence before the sound card is let go (taking it again can take a moment)
RING_OUT = 2.5      # seconds the reverb may go on after the song, as in a saved file
QUIET = 10 ** (-70 / 20)
AHEAD = 4          # blocks rendered ahead (~90 ms) — also how fast slider moves are heard
MOST_AHEAD = 12    # on a computer that can't keep up with that (~280 ms)


def _sounddevice():
    """The sound library. Imported on use: importing it already fails when the computer's sound
    service isn't running, and then the app must still open, and work once it is."""
    import sounddevice

    return sounddevice


def _open_output(sr: int, callback):
    """The sound card. On Windows, WASAPI: low lag, and Windows resamples if the song's rate
    differs from the speakers' (44.1 vs 48 kHz). The older default (MME) adds a lot of delay."""
    sd = _sounddevice()
    opts = dict(samplerate=sr, channels=2, dtype="float32", blocksize=BLOCK, latency=0.15, callback=callback)
    if sys.platform == "win32":
        try:
            api = next(a for a in sd.query_hostapis() if "WASAPI" in a["name"])
            return sd.OutputStream(
                device=api["default_output_device"], extra_settings=sd.WasapiSettings(auto_convert=True), **opts,
            )
        except (StopIteration, sd.PortAudioError, ValueError):
            pass                                    # no WASAPI device: use the system default
    with linux.introduced():
        return sd.OutputStream(**opts)


def _refresh_devices() -> None:
    """Make PortAudio look again at which sound devices exist. Only with no stream open."""
    sd = sys.modules.get("sounddevice")
    if sd is None:
        return
    # Two steps: if starting failed last time there is nothing to stop, but it must start again.
    for step in (sd._terminate, sd._initialize):
        try:
            step()
        except sd.PortAudioError as exc:
            print(f"sound: {exc}", file=sys.stderr)


def _go_first(thread: int) -> None:
    """The computer gives this thread its turn before ordinary work, so the song has no gaps while other
    programs keep it busy. It needs little time, so nothing else gets slower. On Windows only the thread that
    asks; there the sound card's own thread already goes first."""
    if sys.platform == "win32":
        if thread != threading.get_native_id():
            return
        import ctypes

        k32 = ctypes.windll.kernel32
        k32.GetCurrentThread.restype = ctypes.c_void_p
        k32.SetThreadPriority.argtypes = (ctypes.c_void_p, ctypes.c_int)
        k32.SetThreadPriority(k32.GetCurrentThread(), 2)             # THREAD_PRIORITY_HIGHEST
    else:
        linux.go_first(thread)


class Player:
    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._queue: collections.deque = collections.deque()
        self._audio: np.ndarray | None = None
        self._sr = 44100
        self._reader: Reader | None = None
        self._fx: FxChain | None = None
        self._stream = None
        self._stream_sr = 0
        self._stream_device: str | None = None     # the system's speakers when it was opened
        self._system_device: str | None = None     # and now, as far as we know
        self._looked = 0.0
        self._beat = 0.0                           # when the sound card last asked for audio
        self._idle_since: float | None = None
        self._volume = 1.0

        self._params = Params()
        self._pending_seek: float | None = None   # source frame
        self._jumps = 0                            # blocks from before the last jump don't count
        self._ahead = AHEAD
        self._flowing = False                      # the song is being heard: a gap now is a real one
        self._playing = False
        self._gain = 0.0                           # callback-side ramp
        self._position = 0.0                       # source frame being heard
        self._ringing: int | None = None           # after the song: samples the reverb may still ring
        self._over = False                         # everything there is to hear is in the queue
        self.ended = False                         # set when playback reaches the end
        self.broken = False                        # set when the song can't be played on
        self.underruns = 0
        self._card_thread = 0                      # the sound card's own: it hands over the blocks

        self._running = True
        self._thread = threading.Thread(target=self._produce, name="sloreba-render", daemon=True)
        self._thread.start()

    # --- UI-facing API ---------------------------------------------------------------------
    def load(self, audio, sr: int, at: float = 0.0) -> None:
        """Ready to play, from `at` seconds into the song. Works without a sound device too: play() then
        says so."""
        with self._cond:
            self._playing = False
            self._gain = 0.0
            self._queue.clear()
            self._audio = audio
            self._sr = sr
            start = float(np.clip(at * sr, 0, audio.shape[1]))
            self._reader = Reader(audio, sr, self._params, start)
            self._fx = FxChain(sr, self._params)
            self._ringing, self._over = None, False
            self._pending_seek = None
            self._flowing = False
            self._position = start
            self.ended = False

    def set_params(self, p: Params) -> None:
        with self._cond:
            self._params = p
            self._cond.notify()

    def set_volume(self, volume: float) -> None:
        """0..1 as on a volume slider. Squared, so the slider feels even to the ear."""
        self._volume = float(np.clip(volume, 0, 1)) ** 2

    def play(self) -> bool:
        """False if there is no sound device to play on."""
        if self._audio is None:
            return True
        if not self._ensure_stream(self._sr):
            return False
        with self._cond:
            if self.ended or (self._over and not self._queue):
                self._pending_seek = 0.0
            self.ended = False
            self._playing = True
            self._flowing = False
            self._cond.notify()
        return True

    def pause(self) -> None:
        with self._cond:
            self._playing = False

    def toggle(self) -> bool:
        if self._playing:
            self.pause()
            return True
        return self.play()

    def seek(self, fraction: float) -> None:
        with self._cond:
            if self._audio is None:
                return
            target = float(np.clip(fraction, 0, 1)) * self._audio.shape[1]
            if self.ended:                          # it ended a moment ago and nobody has noticed yet:
                self._playing = True                # then it hasn't stopped
            self.ended = self._over = False
            self._jumps += 1
            self._flowing = False
            if self._playing:
                self._pending_seek = target
            else:                                   # silent: just jump
                self._queue.clear()
                self._reader = Reader(self._audio, self._sr, self._params, target)
                self._ringing = None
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
        self._close_stream()

    # --- producer thread -------------------------------------------------------------------
    def _wanted(self) -> bool:
        return (
            self._reader is not None
            and (self._playing or self._pending_seek is not None)
            and len(self._queue) < self._ahead
            and not (self._over and self._pending_seek is None)
        )

    def _produce(self) -> None:
        _go_first(threading.get_native_id())
        broken = 0                                   # blocks in a row that couldn't be made
        first = 0                                    # the sound card's thread that goes first already
        while True:
            if self._card_thread != first:           # every time the sound is opened there is a new one
                first = self._card_thread
                _go_first(first)
            with self._cond:
                while self._running and not self._wanted():
                    self._cond.wait(0.02 if self._playing else 0.5)     # paused: play() wakes it
                if not self._running:
                    return
                reader, fx, p = self._reader, self._fx, self._params
                seek, self._pending_seek = self._pending_seek, None
                audio, sr = self._audio, self._sr
                started, jumps, ringing = reader, self._jumps, self._ringing

            try:
                reader, ringing, made = self._render(reader, fx, p, seek, ringing, audio, sr)
                broken = 0
            except Exception:  # noqa: BLE001 - this thread must live: without it no song plays any more
                broken += 1
                if broken == 1:
                    traceback.print_exc()
                with self._cond:
                    if broken < 3:                      # start afresh where the song was
                        self._recover(started, audio, sr, p, seek)
                    elif self._reader is started:
                        self._playing, self.broken, broken = False, True, 0
                continue

            with self._cond:
                if self._reader is started:         # UI didn't load/jump meanwhile
                    self._reader = reader
                    self._ringing, self._over = ringing, made[2]
                    self._queue.append((*made, jumps))

    @staticmethod
    def _render(reader: Reader, fx: FxChain, p: Params, seek: float | None, ringing: int | None, audio, sr: int):
        """One block. Returns the reader to go on with, how long the reverb still rings, and the block:
        (sound, position after it, whether the song is over)."""
        fx.params = p
        if seek is None and topology(p) != reader.topology:
            seek = reader.position              # tape mode toggled etc.: rebuild in place
        if seek is not None:
            ringing = None
            new = Reader(audio, sr, p, seek)
            old_block = reader.pull(BLOCK)
            start = new.position
            new_block = new.pull(BLOCK)
            ramp = np.linspace(0, 1, BLOCK, dtype=np.float32)
            block = old_block * (1 - ramp) + new_block * ramp
            reader = new
        elif ringing is not None:               # the song is over, its reverb isn't
            start = reader.position
            block = np.zeros((2, BLOCK), np.float32)
        else:
            reader.set_params(p)
            start = reader.position
            block = reader.pull(BLOCK)
        pos = reader.position
        out = fx.process(block, song_times(start, pos, BLOCK, sr) if p.moments else None)
        over = False
        if reader.done:
            ringing = int(sr * RING_OUT) if ringing is None else ringing - BLOCK
            over = p.reverb <= 0 or ringing <= 0 or float(np.abs(out).max()) < QUIET
        return reader, ringing, (out, pos, over)

    def _recover(self, failed: Reader, audio, sr: int, p: Params, seek: float | None) -> None:
        """Making a block went wrong: a new reader and new effects, from the same place."""
        if self._reader is failed:
            try:
                self._reader = Reader(audio, sr, p, failed.position if seek is None else seek)
                self._fx = FxChain(sr, p)
            except Exception:  # noqa: BLE001 - then the next try fails too, and playing stops
                pass

    # --- sound card ------------------------------------------------------------------------
    def check_output(self) -> bool:
        """Call regularly while playing. If the sound card went away (headphones unplugged, a
        Bluetooth speaker switched off) or the system switched to another one (headphones plugged
        in), carry on with the one the system uses now. False, and
        paused, when there is none left."""
        if not self._playing or (self._alive() and not self._moved()):
            return True
        if self._ensure_stream(self._sr):
            return True
        with self._cond:
            self._playing = False
            self._gain = 0.0
        return False

    def rest(self) -> None:
        """Call regularly. After a while without music, let go of the sound card: as long as an app holds
        it, a laptop may not go to sleep. play() takes it again."""
        if self._playing or self._stream is None:
            self._idle_since = None
        elif self._idle_since is None:
            self._idle_since = time.monotonic()
        elif time.monotonic() - self._idle_since >= REST_AFTER:
            self._idle_since = None
            self._gain = 0.0
            self._close_stream()

    def _moved(self, now: bool = False) -> bool:
        """Does the system play through other speakers than our stream does?"""
        def look() -> None:
            self._system_device = default_device.current()

        if now:
            look()
        elif time.monotonic() - self._looked >= LOOK_EVERY:
            self._looked = time.monotonic()
            threading.Thread(target=look, daemon=True).start()       # takes ~25 ms: not on the UI thread
        return self._system_device is not None and self._system_device != self._stream_device

    def _alive(self) -> bool:
        try:
            return (self._stream is not None and self._stream.active
                    and time.monotonic() - self._beat < SILENT_FOR)
        except Exception:  # noqa: BLE001 - the device is gone
            return False

    def _close_stream(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.close()
            except Exception:  # noqa: BLE001
                pass                                # the device is already gone

    def _ensure_stream(self, sr: int) -> bool:
        # Also after a rest: other speakers may have come since, and PortAudio doesn't know them yet.
        gone = self._stream_device is not None and self._moved(now=True)
        gone = gone or (self._stream is not None and not self._alive())
        if self._stream is not None and self._stream_sr == sr and not gone:
            return True
        self._close_stream()
        for attempt in range(2):
            if gone or attempt:
                _refresh_devices()                  # PortAudio only lists devices when it starts
            device = default_device.current()
            try:
                stream = _open_output(sr, self._callback)
                self._beat = time.monotonic()
                stream.start()
            except Exception as exc:  # noqa: BLE001 - no device, or no sound service at all
                print(f"sound: {exc}", file=sys.stderr)
                continue
            self._stream_device = self._system_device = device
            self._stream, self._stream_sr = stream, sr
            return True
        return False

    def _callback(self, outdata, frames, time_info, status) -> None:  # noqa: ARG002
        self._beat = time.monotonic()
        self._card_thread = threading.get_native_id()
        playing = self._playing
        target = self._volume if playing else 0.0
        if self._gain == 0.0 and not playing:
            outdata.fill(0.0)
            return
        try:
            block, pos, done, jumps = self._queue.popleft()
        except IndexError:
            outdata.fill(0.0)
            self.underruns += 1
            if self._flowing:                       # a gap: this computer is busy, so work further ahead
                self._flowing = False
                self._ahead = min(self._ahead + 2, MOST_AHEAD)
            return
        self._flowing = not done
        if frames != BLOCK:   # shouldn't happen with a fixed blocksize; stay safe
            block = np.resize(block, (2, frames))
        if self._gain != target:
            ramp = np.linspace(self._gain, target, frames, dtype=np.float32)
            outdata[:] = (block * ramp).T
            self._gain = target
        elif target == 1.0:
            outdata[:] = block.T
        else:
            outdata[:] = block.T * target
        if jumps != self._jumps:
            return                                  # the tail of what played before a jump
        self._position = pos
        if done:
            self._playing = False
            self._gain = 0.0
            self.ended = True
            self._position = 0.0
