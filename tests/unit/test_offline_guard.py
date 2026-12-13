"""Offline guard: non-loopback connects and lookups raise OfflineGuardError when SILENTSTATES_OFFLINE=1;
loopback stays usable (the explorer's local server and its tests run under the guard).

Each case runs in a subprocess so the result does not depend on how pytest itself was launched.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUARD = ROOT / "tools" / "offline_guard"


def _probe(code, offline=True, extra_env=None):
    env = {k: v for k, v in os.environ.items() if k != "SILENTSTATES_OFFLINE"}
    env.update(extra_env or {})
    env["PYTHONPATH"] = str(GUARD)
    if offline:
        env["SILENTSTATES_OFFLINE"] = "1"
    wrapped = "try:\n" + "".join("    " + l + "\n" for l in code.strip().splitlines()) + \
              "    print('OK')\nexcept Exception as e:\n    print(type(e).__name__)\n"
    out = subprocess.run([sys.executable, "-c", wrapped], env=env, capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_connect_to_public_ip_blocked():
    assert _probe("import socket\ns = socket.socket()\ns.settimeout(2)\ns.connect(('1.1.1.1', 443))") == "OfflineGuardError"


def test_connect_ex_to_public_ip_blocked():
    assert _probe("import socket\ns = socket.socket()\ns.connect_ex(('1.1.1.1', 443))") == "OfflineGuardError"


def test_create_connection_by_name_blocked_before_dns():
    assert _probe("import socket\nsocket.create_connection(('example.org', 443), timeout=2)") == "OfflineGuardError"


def test_getaddrinfo_public_name_blocked():
    assert _probe("import socket\nsocket.getaddrinfo('example.org', 443)") == "OfflineGuardError"


def test_loopback_round_trip_allowed():
    code = """
import socket, threading
srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1)
port = srv.getsockname()[1]
t = threading.Thread(target=lambda: srv.accept()[0].sendall(b'hi')); t.start()
c = socket.create_connection(('localhost', port), timeout=5)
assert c.recv(2) == b'hi'
t.join()
"""
    assert _probe(code) == "OK"


def test_ipv6_loopback_not_blocked_by_guard():
    # Port 9 is normally closed: a real OS error (not OfflineGuardError) proves the guard let it through.
    assert _probe("import socket\ns = socket.socket(socket.AF_INET6)\ns.settimeout(2)\ns.connect(('::1', 9))") != "OfflineGuardError"


def test_guard_inactive_when_flag_unset():
    assert _probe("import socket\nsocket.getaddrinfo('localhost', 80)", offline=False) == "OK"


def test_loopback_proxy_cannot_tunnel_out():
    # With HTTPS_PROXY on loopback, an HTTP client would connect to the (allowed) proxy and leave the machine.
    proxy = {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
             "HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"}
    assert _probe("import os\nassert not any(os.environ.get(k) for k in ('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy')), 'proxy env kept'",
                  extra_env=proxy) == "OK"
    out = _probe("import urllib.request\nurllib.request.urlopen('https://example.org', timeout=3)", extra_env=proxy)
    assert out in ("OfflineGuardError", "URLError"), out


def test_requests_blocked_even_with_proxy_env():
    proxy = {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}
    code = """
import socket, requests
try:
    requests.get('https://example.org', timeout=3)
except Exception as e:
    cause = e
    while cause is not None and not isinstance(cause, socket.OfflineGuardError):
        cause = cause.__cause__ or cause.__context__ or (cause.args[0] if cause.args and isinstance(cause.args[0], BaseException) else None)
    if cause is None:
        raise
    raise cause
"""
    assert _probe(code, extra_env=proxy) == "OfflineGuardError"
