# Runs first in the packaged Linux app: use the PortAudio inside the package.
import ctypes.util
import glob
import os
import sys

_find = ctypes.util.find_library
_ours = glob.glob(os.path.join(sys._MEIPASS, "libportaudio.so*"))
ctypes.util.find_library = lambda name: _ours[0] if name == "portaudio" and _ours else _find(name)
