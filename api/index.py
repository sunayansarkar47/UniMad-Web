"""Vercel Serverless Function entrypoint for UniMed API routes."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from unimed_core import UniMedHandler  # noqa: E402


class handler(UniMedHandler):  # noqa: N801
    """Vercel Python runtime requires a top-level class named `handler`."""
