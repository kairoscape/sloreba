"""Watch Sloreba on a phone for gaps in the music. Only reads what Android counts, touches nothing.
Run nothing else on the phone meanwhile: a busy processor alone makes Bluetooth sound break up.

    python android/tools/gaps.py MINUTES [LOG]

Every ten seconds: how often Android found no sound to play (a gap), how often Bluetooth did, how much of one processor core the app
used, whether the screen is on, and the battery.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

ADB = os.environ.get("ADB") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk/platform-tools/adb.exe")
ASK = """P=$(pidof com.kairoscape.sloreba); echo "pid $P"; [ -n "$P" ] && cat /proc/$P/stat
dumpsys media.audio_flinger | grep -E "^ .*yes +$P/"
dumpsys media_session | grep -A12 "com.kairoscape.sloreba/" | grep -m1 -oE "state=[A-Z]+"
dumpsys power | grep -m1 -oE "mWakefulness=[A-Za-z]+"; dumpsys battery | grep "^ *level"; cat /proc/uptime
echo bluetooth=$(logcat -d -t 20000 | grep bluetooth-a2dp | grep -c "[U]NDERFLOW")"""


def look() -> dict:
    out = subprocess.run([ADB, "shell", ASK], capture_output=True, text=True, errors="replace", timeout=30).stdout
    found: dict = {"tracks": {}}
    for line in out.splitlines():
        if line.startswith("pid "):
            found["pid"] = line[4:].strip()
        elif found.get("pid") and line.startswith(found["pid"] + " ("):
            numbers = line.rsplit(")", 1)[1].split()
            found["busy"] = (int(numbers[11]) + int(numbers[12])) / 100
        elif found.get("pid") and (m := re.match(r"\s+(\d+)\s+yes\s+" + found["pid"] + "/", line)):
            # ... size of the buffer, how much of it is full, a flag, times it ran empty ...
            if n := re.search(r"\s(\d+)r?\s+(\d+)\s+[A-Za-z]\s+(\d+)\s+\d+\s+(?:true|false)", line):
                found["tracks"][m[1]] = f"track {m[1]}: gaps {n[3]}, ready {n[2]} of {n[1]}"
        elif m := re.match(r"\s*(state|mWakefulness|level|bluetooth)[=:]\s*(\w+)", line):
            found[m[1]] = m[2]
        elif re.fullmatch(r"[\d.]+ [\d.]+", line):
            found["at"] = float(line.split()[0])
    return found


def main() -> None:
    end = time.time() + float(sys.argv[1]) * 60
    log = open(sys.argv[2], "a", encoding="utf-8") if len(sys.argv) > 2 else sys.stdout
    before: dict = {}
    while time.time() < end:
        try:
            now = look()
            used = ""
            if before.get("busy") and now.get("busy") and before["pid"] == now["pid"]:
                used = f"{100 * (now['busy'] - before['busy']) / (now['at'] - before['at']):5.1f} %"
            rows = " | ".join(now["tracks"].values()) or "no sound"
            print(time.strftime("%H:%M:%S"), now.get("state", "-"), "screen", now.get("mWakefulness", "-"),
                  f"battery {now.get('level')}", f"core {used}", f"bluetooth breaks in the log {now.get('bluetooth')}", rows, sep="  ", file=log, flush=True)
            before = now
        except (subprocess.TimeoutExpired, OSError) as exc:
            print(time.strftime("%H:%M:%S"), "phone not reached:", type(exc).__name__, file=log, flush=True)
        time.sleep(10)


if __name__ == "__main__":
    main()
