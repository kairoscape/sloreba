"""Loads numpy without the memory it would set aside for multiplying big matrices on every processor core:
over 200 MB, and Sloreba has no big matrices. Import this before anything else that uses numpy."""

import os

NAME = "OPENBLAS_NUM_THREADS"                # only read while numpy loads
_before = os.environ.get(NAME)
os.environ[NAME] = "1"
try:
    import numpy  # noqa: F401
finally:                                     # programs we start, such as the browser, keep their own way
    if _before is None:
        del os.environ[NAME]
    else:
        os.environ[NAME] = _before
