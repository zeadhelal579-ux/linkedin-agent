"""Serve the static public directory only."""
from pathlib import Path
import os
import sys

root = Path(__file__).resolve().parent
os.execv(sys.executable, [sys.executable, str(root / "serve.py"), "4863", str(root / "public")])
