"""Unit tests run against an EMPTY CWC folder, so their results do not depend on whether a real CWC delivery is
installed in data/cwc/. The installed delivery itself is checked by tests/unit/test_cwc_installed_delivery.py, which
reads data/cwc/ directly. This must run before any backend module is imported (config reads the variable once)."""
import os
import pathlib
import tempfile

_EMPTY = pathlib.Path(tempfile.mkdtemp(prefix="terrasense_empty_cwc_"))
os.environ["TERRASENSE_CWC_DIR"] = str(_EMPTY)
REAL_CWC_DIR = pathlib.Path(__file__).resolve().parents[2] / "data" / "cwc"
