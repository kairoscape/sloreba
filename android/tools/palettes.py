"""Write down every theme's colours as the computer works them out, for the test that compares the phone's.

    python android/tools/palettes.py        after a change to src/themes.py or assets/themes
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.themes import included  # noqa: E402

LEFT_OUT = ("key", "light", "scene", "tint")
OUT = ROOT / "android/app/src/test/resources/palettes.json"
data = {f"{t.id}/{'light' if light else 'dark'}": {k: v for k, v in t.palette(light).items() if k not in LEFT_OUT}
        for t in included() for light in (False, True)}
OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
print(f"{len(data)} palettes")
