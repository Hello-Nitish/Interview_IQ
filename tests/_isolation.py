"""
tests/_isolation.py
Redirects all persistence used by the test suite to throw-away locations so that
test runs never write into the user's real data/interviewiq.db or data/sessions/.

Import this module BEFORE any application module in every test file.
"""

import atexit
import os
import shutil
import tempfile

_TEST_ROOT = os.path.join(tempfile.gettempdir(), f"interviewiq_tests_{os.getpid()}")
os.makedirs(_TEST_ROOT, exist_ok=True)

os.environ["INTERVIEWIQ_DB_PATH"] = os.path.join(_TEST_ROOT, "test_interviewiq.db")
os.environ["INTERVIEWIQ_SESSIONS_DIR"] = os.path.join(_TEST_ROOT, "sessions")

# Tests must not load a downloaded model: results would depend on the machine.
os.environ["INTERVIEWIQ_MODEL_DIR"] = os.path.join(_TEST_ROOT, "no-models")
os.environ["INTERVIEWIQ_RERANK_DIR"] = os.path.join(_TEST_ROOT, "no-models")

atexit.register(shutil.rmtree, _TEST_ROOT, ignore_errors=True)
