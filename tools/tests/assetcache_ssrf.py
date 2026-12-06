#!/usr/bin/env python3
"""SSRF guard regression tests for the asset cache.

Run with the app dependencies: PYTHONPATH=src python tools/tests/assetcache_ssrf.py.

Covers the two legs the pre-flight ``ok_url`` check alone does not close:
  * a redirect chain that bends into a private / metadata address, and
  * a DNS-rebinding re-resolution between the check and the connect.
The fix validates-and-*pins* every hop, so the name is resolved exactly once and
each Location is re-vetted before it is followed.
"""
import http.server
import ipaddress
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

import assetcache
from assetcache import AssetCache, IMAGE_TYPES

_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64          # sniffs to image/jpeg
_REAL_GETADDRINFO = socket.getaddrinfo

# Test hostnames → the address the resolver should return. 127.0.0.1 is where
# the loopback server actually listens; "blocked.internal" stands in for a
# rebind / redirect target that must be refused.
_HOSTMAP = {
    "asset.test": "127.0.0.1",
    "rebind.test": "127.0.0.1",
    "blocked.internal": "10.0.0.1",
}
_resolve_counts: dict = {}


def _fake_getaddrinfo(host, port, *a, **k):
    if host in _HOSTMAP:
        _resolve_counts[host] = _resolve_counts.get(host, 0) + 1
        addr = _HOSTMAP[host]
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (addr, port))]
    return _REAL_GETADDRINFO(host, port, *a, **k)


def _real_public_ip(addr: str):
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return None
    if (ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_multicast or ip.is_reserved or ip.is_unspecified):
        return None
    return ip


def _fake_public_ip(addr: str):
    """Treat the loopback the test server binds to as 'public' so the pinning
    and redirect-following logic can run against a real socket; everything else
    keeps the production rule (so 10.0.0.1 is still refused)."""
    if addr == "127.0.0.1":
        return ipaddress.ip_address(addr)
    return _real_public_ip(addr)


class _Handler(http.server.BaseHTTPRequestHandler):
    port = 0           # set by the test once the server is bound
    big_item = 1 << 20
    last_host = None

    def log_message(self, *a):
        pass

    def _redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()

    def do_GET(self):
        _Handler.last_host = self.headers.get("Host")
        base = f"http://asset.test:{self.port}"
        if self.path == "/ok.jpg":
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(_JPEG)
        elif self.path == "/redir-ok":
            self._redirect(f"{base}/ok.jpg")
        elif self.path == "/redir-relative":
            self._redirect("/ok.jpg")
        elif self.path == "/redir-internal":
            self._redirect(f"http://blocked.internal:{self.port}/ok.jpg")
        elif self.path == "/loop":
            self._redirect(f"{base}/loop")
        elif self.path == "/big":
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(_JPEG + b"\x00" * (self.big_item + 16))
        elif self.path == "/html":
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")   # lie: body is HTML
            self.end_headers()
            self.wfile.write(b"<!doctype html><html>nope</html>")
        else:
            self.send_response(404)
            self.end_headers()


class OkUrlRejectionTest(unittest.TestCase):
    """The pre-flight check still refuses the obvious internal targets."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.cache = AssetCache(self.dir, allowed_types=IMAGE_TYPES)

    def test_private_and_special_addresses_refused(self):
        bad = [
            "http://127.0.0.1/x", "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/x", "http://192.168.1.1/x", "http://172.16.0.1/x",
            "http://[::1]/x", "http://0.0.0.0/x", "http://localhost/x",
        ]
        def resolver(host, port, *a, **k):
            # localhost → loopback; the rest are already IP literals.
            addr = "127.0.0.1" if host == "localhost" else host
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (addr, port))]
        with patch.object(assetcache.socket, "getaddrinfo", resolver):
            for u in bad:
                self.assertFalse(self.cache.ok_url(u), u)

    def test_non_http_scheme_refused(self):
        for u in ["file:///etc/passwd", "gopher://x/", "ftp://x/", "data:text/plain,hi"]:
            self.assertFalse(self.cache.ok_url(u), u)

    def test_mixed_public_private_dns_refused(self):
        # One private answer in the set poisons the whole name.
        def resolver(host, port, *a, **k):
            return [
                (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", port)),
                (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("10.1.2.3", port)),
            ]
        with patch.object(assetcache.socket, "getaddrinfo", resolver):
            self.assertFalse(self.cache.ok_url("http://split-horizon.example/x"))

    def test_public_host_allowed(self):
        def resolver(host, port, *a, **k):
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", port))]
        with patch.object(assetcache.socket, "getaddrinfo", resolver):
            self.assertTrue(self.cache.ok_url("https://cdn.example/cover.jpg"))


class FetchPinningTest(unittest.TestCase):
    """End-to-end against a real loopback socket, with the resolver and the
    is-public rule patched so 127.0.0.1 stands in for a public asset host."""

    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.srv.server_address[1]
        _Handler.port = cls.port
        cls.t = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.t.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.cache = AssetCache(self.dir, allowed_types=IMAGE_TYPES, max_item_mb=1)
        _resolve_counts.clear()
        _Handler.last_host = None
        self.p_resolve = patch.object(assetcache.socket, "getaddrinfo", _fake_getaddrinfo)
        self.p_public = patch.object(assetcache, "_public_ip", _fake_public_ip)
        self.p_resolve.start()
        self.p_public.start()

    def tearDown(self):
        self.p_resolve.stop()
        self.p_public.stop()

    def url(self, path):
        return f"http://asset.test:{self.port}{path}"

    # --- the asset still loads -------------------------------------------
    def test_direct_fetch_succeeds_and_pins(self):
        # _fetch resolves the host once and dials that IP — urllib3 never does a
        # second, rebindable lookup of the name.
        data = self.cache._fetch(self.url("/ok.jpg"))
        self.assertIsNotNone(data)
        self.assertEqual(data[:3], b"\xff\xd8\xff")
        self.assertEqual(_resolve_counts.get("asset.test"), 1)
        # The real hostname is presented to the origin even though we dialled an IP.
        self.assertEqual(_Handler.last_host, f"asset.test:{self.port}")

    def test_get_caches_and_serves(self):
        got = self.cache.get(self.url("/ok.jpg"))
        self.assertIsNotNone(got)
        data, ct = got
        self.assertEqual(data[:3], b"\xff\xd8\xff")
        self.assertEqual(ct, "image/jpeg")

    def test_legit_redirect_is_followed(self):
        self.assertIsNotNone(self.cache.get(self.url("/redir-ok")))
        self.assertIsNotNone(self.cache.get(self.url("/redir-relative")))

    # --- the SSRF legs are closed ----------------------------------------
    def test_redirect_into_private_is_refused(self):
        # asset.test → 302 → blocked.internal (10.0.0.1): must not be followed.
        self.assertIsNone(self.cache.get(self.url("/redir-internal")))
        self.assertEqual(_resolve_counts.get("blocked.internal"), 1)  # vetted, then rejected

    def test_redirect_loop_is_bounded(self):
        self.assertIsNone(self.cache.get(self.url("/loop")))

    # --- the other guards still hold -------------------------------------
    def test_oversize_body_refused(self):
        self.assertIsNone(self.cache.get(self.url("/big")))

    def test_wrong_type_refused(self):
        self.assertIsNone(self.cache.get(self.url("/html")))


class PinnedAdapterWiringTest(unittest.TestCase):
    """The adapter must carry SNI + cert-hostname for https, and rewrite the
    dialled host to the pinned IP while keeping the real Host header."""

    def test_https_sets_sni_and_cert_hostname(self):
        a = assetcache._PinnedAdapter("https", "cdn.example", "93.184.216.34")
        kw = a.poolmanager.connection_pool_kw
        self.assertEqual(kw.get("server_hostname"), "cdn.example")
        self.assertEqual(kw.get("assert_hostname"), "cdn.example")

    def test_http_omits_tls_kwargs(self):
        a = assetcache._PinnedAdapter("http", "cdn.example", "93.184.216.34")
        kw = a.poolmanager.connection_pool_kw
        self.assertNotIn("server_hostname", kw)
        self.assertNotIn("assert_hostname", kw)


if __name__ == "__main__":
    unittest.main()
