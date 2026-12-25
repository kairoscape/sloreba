"""Download Rubber Band's source for the Android app into android/rubberband, the same pinned one as the
computer's app uses, checked against the same SHA-256.

    python android/tools/fetch_rubberband.py [path/to/source.tar.gz]
"""

import io
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from build_rubberband import SHA256, URL, digest  # noqa: E402

TO = ROOT / "android" / "rubberband"


def main() -> None:
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=120) as r:  # noqa: S310 (fixed https address)
            data = r.read()
    with tempfile.TemporaryDirectory(dir=ROOT / "android") as tmp:
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            got = digest(tar)
            if got != SHA256:
                raise SystemExit(f"The Rubber Band source is not the expected one ({got}).")
            tar.extractall(tmp, filter="data")
        source = next(p for p in Path(tmp).iterdir() if p.is_dir())
        shutil.rmtree(TO, ignore_errors=True)
        shutil.move(source, TO)


if __name__ == "__main__":
    main()
