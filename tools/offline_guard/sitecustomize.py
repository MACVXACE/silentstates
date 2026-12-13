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
    import socket as _sock

    class OfflineGuardError(RuntimeError):
        """Raised when network access is attempted while SILENTSTATES_OFFLINE=1."""

    _LOOPBACK = {None, "", "localhost", "127.0.0.1", "::1"}
    _orig_connect = _sock.socket.connect
    _orig_connect_ex = _sock.socket.connect_ex
    _orig_getaddrinfo = _sock.getaddrinfo

    def _is_loopback(addr):
        host = addr[0] if isinstance(addr, (tuple, list)) and len(addr) > 0 else addr
        if isinstance(host, bytes):
            host = host.decode("utf-8", errors="ignore")
        return host in _LOOPBACK

    def _guarded_connect(self, address, *args, **kwargs):
        if _is_loopback(address):
            return _orig_connect(self, address, *args, **kwargs)
        raise OfflineGuardError(f"SILENTSTATES_OFFLINE=1: network access blocked (connect to {address!r})")

    def _guarded_connect_ex(self, address, *args, **kwargs):
        if _is_loopback(address):
            return _orig_connect_ex(self, address, *args, **kwargs)
        raise OfflineGuardError(f"SILENTSTATES_OFFLINE=1: network access blocked (connect_ex to {address!r})")

    def _guarded_getaddrinfo(host, *args, **kwargs):
        h = host.decode("utf-8", errors="ignore") if isinstance(host, bytes) else host
        if h not in _LOOPBACK:
            raise OfflineGuardError(f"SILENTSTATES_OFFLINE=1: network access blocked (resolve {h!r})")
        return _orig_getaddrinfo(host, *args, **kwargs)

    _sock.socket.connect = _guarded_connect
    _sock.socket.connect_ex = _guarded_connect_ex
    _sock.getaddrinfo = _guarded_getaddrinfo
