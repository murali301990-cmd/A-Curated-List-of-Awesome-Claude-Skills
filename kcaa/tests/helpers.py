import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
BUCK = FIXTURES / "buck"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def copy_buck_project() -> Path:
    """Copy the fixture project to a temp dir so tests may write outputs."""
    tmp = Path(tempfile.mkdtemp(prefix="kcaa_test_"))
    dst = tmp / "buck"
    shutil.copytree(BUCK, dst)
    return dst


def has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except ImportError:
        return False


os.environ.setdefault("KCAA_SETTINGS", str(Path(tempfile.gettempdir()) / "kcaa_test_settings.json"))
