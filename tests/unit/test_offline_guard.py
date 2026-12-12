"""The offline guard must make socket.connect raise when SILENTSTATES_OFFLINE=1.

Runs in a subprocess so the result does not depend on how pytest itself was launched.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUARD = ROOT / "tools" / "offline_guard"

PROBE = """
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    s.connect(("127.0.0.1", 9))
except Exception as e:
    print(type(e).__name__)
else:
    print("CONNECTED")
"""


def _run(offline):
    env = {k: v for k, v in os.environ.items() if k != "SILENTSTATES_OFFLINE"}
    env["PYTHONPATH"] = str(GUARD)
    if offline:
        env["SILENTSTATES_OFFLINE"] = "1"
    out = subprocess.run([sys.executable, "-c", PROBE], env=env, capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_connect_blocked_when_offline():
    assert _run(offline=True) == "OfflineGuardError"


def test_connect_not_blocked_when_flag_unset():
    # Port 9 on localhost is normally closed: the real OS error proves the guard stayed out of the way.
    assert _run(offline=False) != "OfflineGuardError"


def test_create_connection_blocked_when_offline():
    probe = "import socket\ntry:\n    socket.create_connection(('example.org', 443), timeout=2)\nexcept Exception as e:\n    print(type(e).__name__)\n"
    env = dict(os.environ, PYTHONPATH=str(GUARD), SILENTSTATES_OFFLINE="1")
    out = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, timeout=30)
    assert out.stdout.strip() == "OfflineGuardError", out.stderr
