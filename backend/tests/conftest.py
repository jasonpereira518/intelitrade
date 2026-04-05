"""
Add the backend/ directory to sys.path so tests can import from services/,
models/, etc. without installing the package.

Works when pytest is invoked from either the project root or backend/:
    pytest backend/tests/test_scoring.py   (from project root)
    pytest tests/test_scoring.py           (from backend/)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
