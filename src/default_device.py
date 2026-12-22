"""Which speakers Windows uses right now, so playback can follow when headphones are plugged in.

PortAudio reads the default device once and stays on it. Linux needs none of this: PulseAudio and
PipeWire move a playing stream by themselves.
"""

from __future__ import annotations

import sys


def current() -> str | None:
    """An id for the default output. None if there is none, or where this isn't needed."""
    if sys.platform != "win32":
        return None
    try:
        return _windows()
    except (OSError, AttributeError, ValueError):
        return None


def _windows() -> str | None:
    import ctypes
    import uuid
    from ctypes import POINTER, WINFUNCTYPE, byref, c_uint32, c_void_p, c_wchar_p

    ole = ctypes.WinDLL("ole32")
    ole.CoInitializeEx.argtypes = (c_void_p, c_uint32)
    ole.CoCreateInstance.argtypes = (c_void_p, c_void_p, c_uint32, c_void_p, POINTER(c_void_p))
    ole.CoTaskMemFree.argtypes = (c_void_p,)
    ole.CoTaskMemFree.restype = None

    def method(obj, index, *types):
        """Method number `index` of a COM object."""
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        return lambda *args: WINFUNCTYPE(ctypes.c_long, c_void_p, *types)(table[index])(obj, *args)

    started = ole.CoInitializeEx(None, 2)                    # 2: the kind Qt uses on this thread
    enumerator, device, text = c_void_p(), c_void_p(), c_void_p()
    try:
        clsid = uuid.UUID("BCDE0395-E52F-467C-8E3D-C4579291692E").bytes_le      # MMDeviceEnumerator
        iid = uuid.UUID("A95664D2-9614-4F35-A746-DE8DB63617E6").bytes_le        # IMMDeviceEnumerator
        if ole.CoCreateInstance(clsid, None, 23, iid, byref(enumerator)) < 0:
            return None
        # GetDefaultAudioEndpoint(eRender, eMultimedia): the one PortAudio picks
        if method(enumerator, 4, c_uint32, c_uint32, POINTER(c_void_p))(0, 1, byref(device)) < 0:
            return None
        if method(device, 5, POINTER(c_void_p))(byref(text)) < 0:                # GetId
            return None
        return ctypes.cast(text, c_wchar_p).value
    finally:
        if text:
            ole.CoTaskMemFree(text)
        for obj in (device, enumerator):
            if obj:
                method(obj, 2)()                             # Release
        if started >= 0:
            ole.CoUninitialize()
