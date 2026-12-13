"""SilentStates offline guard.

Loaded automatically at interpreter start when tools/offline_guard is on PYTHONPATH (the Makefile's OFF prefix).
When SILENTSTATES_OFFLINE=1, every non-loopback socket.connect / connect_ex and every non-loopback name lookup
(socket.getaddrinfo) raises OfflineGuardError. Loopback (localhost, 127.0.0.0/8, ::1) and Unix sockets stay allowed,
so the local explorer server and its tests work under the guard. Any sitecustomize this file shadows (e.g. Homebrew's)
is still executed first.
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
    import ipaddress
    import socket

    # A loopback HTTP(S) proxy would otherwise tunnel traffic out through an allowed loopback connect.
    # Drop every proxy setting so clients connect directly, which the name-lookup guard below then blocks.
    for _var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "FTP_PROXY", "WS_PROXY", "WSS_PROXY"):
        os.environ.pop(_var, None)
        os.environ.pop(_var.lower(), None)

    class OfflineGuardError(ConnectionError):
        pass

    _LOOPBACK_NAMES = {None, "", "localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}

    def _is_loopback_host(host):
        if isinstance(host, bytes):
            host = host.decode("ascii", "ignore")
        if host in _LOOPBACK_NAMES:
            return True
        try:
            return ipaddress.ip_address(str(host).split("%", 1)[0]).is_loopback
        except ValueError:
            return False

    def _is_allowed(sock, address):
        if getattr(socket, "AF_UNIX", None) is not None and sock.family == socket.AF_UNIX:
            return True
        if isinstance(address, tuple) and address:
            return _is_loopback_host(address[0])
        return False

    _orig_connect = socket.socket.connect
    _orig_connect_ex = socket.socket.connect_ex
    _orig_getaddrinfo = socket.getaddrinfo

    def _guarded_connect(self, address, *args, **kwargs):
        if not _is_allowed(self, address):
            raise OfflineGuardError(f"SILENTSTATES_OFFLINE=1: network access blocked (connect to {address!r})")
        return _orig_connect(self, address, *args, **kwargs)

    def _guarded_connect_ex(self, address, *args, **kwargs):
        if not _is_allowed(self, address):
            raise OfflineGuardError(f"SILENTSTATES_OFFLINE=1: network access blocked (connect_ex to {address!r})")
        return _orig_connect_ex(self, address, *args, **kwargs)

    def _guarded_getaddrinfo(host, *args, **kwargs):
        if not _is_loopback_host(host):
            raise OfflineGuardError(f"SILENTSTATES_OFFLINE=1: network access blocked (lookup of {host!r})")
        return _orig_getaddrinfo(host, *args, **kwargs)

    socket.socket.connect = _guarded_connect
    socket.socket.connect_ex = _guarded_connect_ex
    socket.getaddrinfo = _guarded_getaddrinfo
    socket.OfflineGuardError = OfflineGuardError
