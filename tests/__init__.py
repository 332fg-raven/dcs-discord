import sys
from pathlib import Path

# the bridge is run as scripts, not installed as a package
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bridge"))
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
