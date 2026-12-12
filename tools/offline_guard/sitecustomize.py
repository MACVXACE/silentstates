"""SilentStates offline guard.

Loaded automatically at interpreter start when tools/offline_guard is on PYTHONPATH (the Makefile's OFF prefix).
When SILENTSTATES_OFFLINE=1, every socket.connect / connect_ex raises OfflineGuardError, so no offline target can
touch the network. Any sitecustomize this file shadows (e.g. Homebrew's) is still executed first.
"""
import os
import sys


def _run_shadowed_sitecustomize():
    here = os.path.dirname(os.path.abspath(__file__))
    for entry in sys.path:
        if not entry or os.path.abspath(entry) == here:
            continue
        candidate = os.path.join(entry, "sitecustomize.py")
        if os.path.isfile(candidate):
            with open(candidate, "rb") as f:
                exec(compile(f.read(), candidate, "exec"), {"__name__": "sitecustomize", "__file__": candidate})
            return


_run_shadowed_sitecustomize()

if os.environ.get("SILENTSTATES_OFFLINE") == "1":
    import socket

    class OfflineGuardError(ConnectionError):
        pass

    def _blocked(self, address, *args, **kwargs):
        raise OfflineGuardError(f"SILENTSTATES_OFFLINE=1: network access blocked (connect to {address!r})")

    socket.socket.connect = _blocked
    socket.socket.connect_ex = _blocked
