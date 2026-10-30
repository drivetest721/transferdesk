"""Validate the shared loaders/API inputs used by the notebook and backend."""
from pathlib import Path
import subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
subprocess.run([sys.executable,'-m','pytest','backend/tests/test_api.py','backend/tests/test_engine.py','-q'],cwd=ROOT,check=True)
