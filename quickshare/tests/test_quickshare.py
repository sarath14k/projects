"""Unit and integration tests for quickshare (stdlib unittest only).

Run from the project directory with:  python3 -m unittest discover -s tests -v
"""

import base64
import http.client
import importlib.machinery
import importlib.util
import os
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

# --------------------------------------------------------------------------
# Load the extensionless "quickshare" script as a Python module.
# --------------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parent.parent
SCRIPT_PATH = PROJECT_DIR / "quickshare"
_loader = importlib.machinery.SourceFileLoader("quickshare_module", str(SCRIPT_PATH))
_spec = importlib.util.spec_from_loader("quickshare_module", _loader)
qs = importlib.util.module_from_spec(_spec)
_loader.exec_module(qs)

DAV = "{DAV:}"


def basic_auth(user, password):
    """Build an HTTP Basic Authorization header value."""
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    return "Basic " + token


def parse_multistatus(data):
    """Parse a PROPFIND body into {href: prop_element} (asserts 207 structure)."""
    root = ET.fromstring(data)
    assert root.tag == DAV + "multistatus", root.tag
    result = {}
    for response in root.findall(DAV + "response"):
        href = response.findtext(DAV + "href")
        propstat = response.find(DAV + "propstat")
        assert propstat.findtext(DAV + "status") == "HTTP/1.1 200 OK"
        result[href] = propstat.find(DAV + "prop")
    return result


def is_collection(prop):
    """True when a PROPFIND prop element marks the resource as a collection."""
    return prop.find(DAV + "resourcetype/" + DAV + "collection") is not None


# --------------------------------------------------------------------------
# Base class: runs a real server on 127.0.0.1 with an ephemeral port
# --------------------------------------------------------------------------
class BaseServerTest(unittest.TestCase):
    PUBLIC = True
    USER = None
    PASSWORD = None
    MAX_UPLOAD = 0

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="quickshare-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.server = None
        self.thread = None
        self.start_server()

    def start_server(self, public=None, user=None, password=None,
                     max_upload_bytes=None, idle_timeout=0.0):
        """(Re)start the test server with optional config overrides."""
        self.stop_server()
        self.server = qs.create_server(
            self.root, bind="127.0.0.1", port=0,
            public=self.PUBLIC if public is None else public,
            user=self.USER if user is None else user,
            password=self.PASSWORD if password is None else password,
            max_upload_bytes=self.MAX_UPLOAD if max_upload_bytes is None else max_upload_bytes,
            idle_timeout=idle_timeout, quiet=True,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        """Shut the server down and wait for its thread (idempotent)."""
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            if self.thread is not None:
                self.thread.join(timeout=5)
            self.server = None

    def request(self, method, path, body=None, headers=None, encode_chunked=False):
        """Send one HTTP request and return (status, headers, body_bytes)."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {},
                         encode_chunked=encode_chunked)
            response = conn.getresponse()
            data = response.read()
            return response.status, response.headers, data
        finally:
            conn.close()

    def write(self, relpath, data):
        """Create a file below the shared root."""
        path = self.root / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def temp_leftovers(self):
        """Names of any quickshare temp files left in the root tree."""
        return [str(p.relative_to(self.root)) for p in self.root.rglob(".quickshare-*")]


# --------------------------------------------------------------------------
# Directory listing, downloads, ranges, path security
# --------------------------------------------------------------------------
class TestListingAndDownload(BaseServerTest):

    def test_directory_listing_html_and_head(self):
        self.write("hello world.txt", b"hello world")
        (self.root / "docs").mkdir()
        self.write("docs/guide.md", b"# guide")

        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type"))
        page = body.decode("utf-8")
        # Links are percent-encoded and directories get a trailing slash.
        self.assertIn('href="/hello%20world.txt"', page)
        self.assertIn('href="/docs/"', page)
        self.assertIn("hello world.txt", page)
        self.assertIn("11 B", page)
        # Browser upload UI hooks (form, drop zone, JS).
        self.assertIn('id="upload-form"', page)
        self.assertIn('id="drop"', page)
        self.assertIn("fetch(", page)
        self.assertIn("method: 'PUT'", page)
        # Root has no parent link.
        self.assertNotIn("Parent folder", page)

        # Subdirectory listing links back to its parent and shows its files.
        status, _, body = self.request("GET", "/docs/")
        self.assertEqual(status, 200)
        sub = body.decode("utf-8")
        self.assertIn('href="/"', sub)
        self.assertIn("Parent folder", sub)
        self.assertIn('href="/docs/guide.md"', sub)

        # HEAD returns the same headers with no body.
        status, head_headers, head_body = self.request("HEAD", "/")
        self.assertEqual(status, 200)
        self.assertEqual(head_body, b"")
        self.assertEqual(head_headers.get("Content-Length"), str(len(page.encode("utf-8"))))

    def test_empty_directory_listing(self):
        status, _, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("This folder is empty.", body.decode("utf-8"))

    def test_listing_escapes_html_in_filenames(self):
        self.write("<script>alert(1)<-script>.txt", b"x")
        status, _, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        page = body.decode("utf-8")
        self.assertNotIn("<script>alert(1)<-script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;-script&gt;.txt", page)

    def test_download_file_headers_and_head(self):
        payload = bytes(range(100))
        self.write("data.bin", payload)
        self.write("page.txt", b"plain text")
        self.write("pic.png", b"\x89PNG\r\n")
        self.write("empty.dat", b"")

        status, headers, body = self.request("GET", "/data.bin")
        self.assertEqual(status, 200)
        self.assertEqual(body, payload)
        self.assertEqual(headers.get("Content-Length"), "100")
        self.assertEqual(headers.get("Content-Type"), "application/octet-stream")
        self.assertEqual(headers.get("Accept-Ranges"), "bytes")
        self.assertIsNotNone(headers.get("Last-Modified"))
        self.assertTrue(headers.get("Last-Modified").endswith("GMT"))

        self.assertEqual(self.request("GET", "/page.txt")[1].get("Content-Type"), "text/plain")
        self.assertEqual(self.request("GET", "/pic.png")[1].get("Content-Type"), "image/png")
        status, headers, body = self.request("GET", "/empty.dat")
        self.assertEqual((status, body, headers.get("Content-Length")), (200, b"", "0"))

        status, headers, body = self.request("HEAD", "/data.bin")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertEqual(headers.get("Content-Length"), "100")
        self.assertIsNotNone(headers.get("Last-Modified"))

        self.assertEqual(self.request("GET", "/missing.txt")[0], 404)
        self.assertEqual(self.request("HEAD", "/missing.txt")[0], 404)

    def test_uri_encoded_filename_download(self):
        self.write("caf\u00e9 notes.txt", b"unicode content")
        status, _, body = self.request("GET", "/caf%C3%A9%20notes.txt")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"unicode content")
        # Query strings are ignored for GET/HEAD.
        self.assertEqual(self.request("GET", "/caf%C3%A9%20notes.txt?download=1")[0], 200)

    def test_range_requests(self):
        payload = b"0123456789" * 10  # 100 bytes
        self.write("range.bin", payload)

        # Explicit start-end.
        status, headers, body = self.request("GET", "/range.bin", headers={"Range": "bytes=0-9"})
        self.assertEqual(status, 206)
        self.assertEqual(body, b"0123456789")
        self.assertEqual(headers.get("Content-Range"), "bytes 0-9/100")
        self.assertEqual(headers.get("Content-Length"), "10")

        # Open-ended range.
        status, headers, body = self.request("GET", "/range.bin", headers={"Range": "bytes=90-"})
        self.assertEqual(status, 206)
        self.assertEqual(body, payload[90:])
        self.assertEqual(headers.get("Content-Range"), "bytes 90-99/100")

        # Suffix range (last N bytes).
        status, headers, body = self.request("GET", "/range.bin", headers={"Range": "bytes=-5"})
        self.assertEqual(status, 206)
        self.assertEqual(body, b"56789")
        self.assertEqual(headers.get("Content-Range"), "bytes 95-99/100")

        # End beyond EOF is clamped to the last byte.
        status, headers, body = self.request("GET", "/range.bin", headers={"Range": "bytes=50-500"})
        self.assertEqual(status, 206)
        self.assertEqual(body, payload[50:])
        self.assertEqual(headers.get("Content-Range"), "bytes 50-99/100")
        self.assertEqual(headers.get("Content-Length"), str(len(payload[50:])))

        # Unsatisfiable ranges -> 416 with total size.
        for bad in ("bytes=100-", "bytes=150-160", "bytes=5-3", "bytes=-0"):
            status, headers, body = self.request("GET", "/range.bin", headers={"Range": bad})
            self.assertEqual(status, 416, bad)
            self.assertEqual(headers.get("Content-Range"), "bytes */100", bad)

        # Malformed and multi-range headers are ignored -> full 200 response.
        for ignored in ("bytes=abc", "bytes=0-1,4-5", "items=0-5", "bytes=-"):
            status, headers, body = self.request("GET", "/range.bin", headers={"Range": ignored})
            self.assertEqual(status, 200, ignored)
            self.assertEqual(body, payload, ignored)

        # HEAD with a range reports 206 headers without a body.
        status, headers, body = self.request("HEAD", "/range.bin", headers={"Range": "bytes=0-9"})
        self.assertEqual((status, body), (206, b""))
        self.assertEqual(headers.get("Content-Length"), "10")

        # Empty files cannot satisfy ranges.
        self.write("empty.bin", b"")
        status, headers, _ = self.request("GET", "/empty.bin", headers={"Range": "bytes=0-0"})
        self.assertEqual(status, 416)
        self.assertEqual(headers.get("Content-Range"), "bytes */0")

    def test_path_traversal_and_nul_rejected(self):
        outside = tempfile.TemporaryDirectory(prefix="quickshare-outside-")
        self.addCleanup(outside.cleanup)
        secret = Path(outside.name) / "secret.txt"
        secret.write_bytes(b"top secret")
        self.write("inside.txt", b"inside")

        for bad in ("/../etc/passwd", "/%2e%2e/etc/passwd", "/%2e%2e%2fetc%2fpasswd",
                    "/sub/../../etc/passwd", "/a/%2E%2E/b", "/..", "/%2e%2e/"):
            for method in ("GET", "HEAD"):
                status, _, _ = self.request(method, bad)
                self.assertEqual(status, 403, f"{method} {bad}")
            self.assertEqual(self.request("PUT", bad, body=b"x")[0], 403, bad)
            self.assertEqual(self.request("DELETE", bad)[0], 403, bad)
            self.assertEqual(self.request("PROPFIND", bad, headers={"Depth": "1"})[0], 403, bad)
            self.assertEqual(self.request("MKCOL", bad)[0], 403, bad)
        self.assertFalse((self.root.parent / "etc").exists())
        self.assertEqual((self.root / "inside.txt").read_bytes(), b"inside")

        # NUL bytes (raw or percent-encoded) are rejected with 400.
        for bad in ("/%00", "/inside.txt%00.png", "/a%00b/c"):
            self.assertEqual(self.request("GET", bad)[0], 400, bad)
            self.assertEqual(self.request("PUT", bad, body=b"x")[0], 400, bad)
            self.assertEqual(self.request("DELETE", bad)[0], 400, bad)

        # Invalid UTF-8 percent encoding is rejected with 400.
        self.assertEqual(self.request("GET", "/%ff%fe")[0], 400)
        self.assertEqual(self.request("GET", "/%c3%28")[0], 400)

        # Harmless dot/duplicate-slash normalisation still works.
        self.assertEqual(self.request("GET", "/./inside.txt")[0], 200)
        self.assertEqual(self.request("GET", "//inside.txt")[0], 200)
        self.assertEqual(self.request("GET", "/")[0], 200)

    def test_symlink_escape_blocked(self):
        outside = tempfile.TemporaryDirectory(prefix="quickshare-outside-")
        self.addCleanup(outside.cleanup)
        outside_dir = Path(outside.name).resolve()
        secret = outside_dir / "secret.txt"
        secret.write_bytes(b"top secret")
        self.write("inside.txt", b"inside")
        (self.root / "link.txt").symlink_to(secret)
        (self.root / "linkdir").symlink_to(outside_dir)
        (self.root / "broken_out").symlink_to(outside_dir / "missing.txt")

        # Direct access through an escaping symlink is forbidden.
        self.assertEqual(self.request("GET", "/link.txt")[0], 403)
        self.assertEqual(self.request("HEAD", "/link.txt")[0], 403)
        self.assertEqual(self.request("PUT", "/link.txt", body=b"pwned")[0], 403)
        self.assertEqual(self.request("DELETE", "/link.txt")[0], 403)
        self.assertEqual(self.request("PROPFIND", "/link.txt", headers={"Depth": "0"})[0], 403)
        self.assertEqual(self.request("PUT", "/broken_out", body=b"pwned")[0], 403)
        self.assertEqual(self.request("GET", "/linkdir/secret.txt")[0], 403)
        self.assertEqual(self.request("PUT", "/linkdir/new.txt", body=b"pwned")[0], 403)
        self.assertEqual(self.request("MKCOL", "/linkdir/newdir")[0], 403)
        self.assertEqual(self.request("DELETE", "/linkdir/secret.txt")[0], 403)
        self.assertEqual(secret.read_bytes(), b"top secret")
        self.assertFalse((outside_dir / "new.txt").exists())
        self.assertFalse((outside_dir / "newdir").exists())

        # Escaping symlinks are not advertised in listings or PROPFIND.
        _, _, listing = self.request("GET", "/")
        self.assertNotIn(b"link.txt", listing)
        self.assertNotIn(b"linkdir", listing)
        self.assertIn(b"inside.txt", listing)
        status, _, body = self.request("PROPFIND", "/", headers={"Depth": "1"})
        self.assertEqual(status, 207)
        self.assertEqual(set(parse_multistatus(body)), {"/", "/inside.txt"})

    def test_symlink_inside_root_is_allowed(self):
        target = self.write("real.txt", b"real content")
        (self.root / "alias.txt").symlink_to(target)
        status, _, body = self.request("GET", "/alias.txt")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"real content")


# --------------------------------------------------------------------------
# PUT uploads
# --------------------------------------------------------------------------
class TestUploads(BaseServerTest):

    def test_put_creates_file_atomically(self):
        status, headers, _ = self.request("PUT", "/new.txt", body=b"hello upload")
        self.assertEqual(status, 201)
        self.assertEqual((self.root / "new.txt").read_bytes(), b"hello upload")
        self.assertEqual(headers.get("Location"), "/new.txt")
        # No temporary files left behind.
        self.assertEqual(sorted(os.listdir(self.root)), ["new.txt"])
        self.assertEqual(self.temp_leftovers(), [])

    def test_put_overwrites_existing_file(self):
        self.write("file.txt", b"old content")
        status, _, _ = self.request("PUT", "/file.txt", body=b"new content!")
        self.assertEqual(status, 204)
        self.assertEqual((self.root / "file.txt").read_bytes(), b"new content!")
        self.assertEqual(sorted(os.listdir(self.root)), ["file.txt"])

    def test_put_empty_body(self):
        status, _, _ = self.request("PUT", "/empty.txt", body=b"")
        self.assertEqual(status, 201)
        self.assertEqual((self.root / "empty.txt").read_bytes(), b"")

    def test_put_large_body_streamed(self):
        payload = os.urandom(300 * 1024 + 17)
        self.assertEqual(self.request("PUT", "/big.bin", body=payload)[0], 201)
        self.assertEqual((self.root / "big.bin").read_bytes(), payload)
        status, headers, body = self.request("GET", "/big.bin")
        self.assertEqual((status, body), (200, payload))
        self.assertEqual(headers.get("Content-Length"), str(len(payload)))

    def test_put_to_directory_rejected(self):
        (self.root / "sub").mkdir()
        status, headers, _ = self.request("PUT", "/sub", body=b"x")
        self.assertEqual(status, 405)
        self.assertIn("PUT", headers.get("Allow"))
        self.assertTrue((self.root / "sub").is_dir())
        # Root itself is also a directory.
        self.assertEqual(self.request("PUT", "/", body=b"x")[0], 405)
        self.assertEqual(self.request("PUT", "/sub/", body=b"x")[0], 405)
        self.assertEqual(os.listdir(self.root), ["sub"])

    def test_put_requires_existing_parent(self):
        status, _, _ = self.request("PUT", "/missing/file.txt", body=b"x")
        self.assertEqual(status, 409)
        self.assertFalse((self.root / "missing").exists())
        self.assertEqual(self.temp_leftovers(), [])

    def test_put_over_escaping_symlink_dir_rejected(self):
        outside = tempfile.TemporaryDirectory(prefix="quickshare-outside-")
        self.addCleanup(outside.cleanup)
        (self.root / "out").symlink_to(outside.name)
        self.assertEqual(self.request("PUT", "/out/file.txt", body=b"x")[0], 403)
        self.assertEqual(os.listdir(outside.name), [])

    def test_upload_size_limit_content_length(self):
        self.start_server(max_upload_bytes=1000)
        # Exactly at the limit is accepted.
        self.assertEqual(self.request("PUT", "/ok.bin", body=b"a" * 1000)[0], 201)
        self.assertEqual((self.root / "ok.bin").stat().st_size, 1000)
        # One byte over is rejected with 413 and leaves nothing behind.
        status, _, _ = self.request("PUT", "/too-big.bin", body=b"a" * 1001)
        self.assertEqual(status, 413)
        self.assertFalse((self.root / "too-big.bin").exists())
        # An existing file is not modified by a rejected overwrite.
        status, _, _ = self.request("PUT", "/ok.bin", body=b"b" * 1001)
        self.assertEqual(status, 413)
        self.assertEqual((self.root / "ok.bin").read_bytes(), b"a" * 1000)
        self.assertEqual(self.temp_leftovers(), [])
        self.assertEqual(sorted(os.listdir(self.root)), ["ok.bin"])

    def test_chunked_transfer_encoding(self):
        status, _, _ = self.request("PUT", "/chunked.bin", body=iter([b"a" * 300, b"b" * 200]),
                                    encode_chunked=True)
        self.assertEqual(status, 201)
        self.assertEqual((self.root / "chunked.bin").read_bytes(), b"a" * 300 + b"b" * 200)

    def test_upload_size_limit_chunked(self):
        self.start_server(max_upload_bytes=1000)
        status, _, _ = self.request("PUT", "/chunked-big.bin",
                                    body=iter([b"x" * 700, b"y" * 700]), encode_chunked=True)
        self.assertEqual(status, 413)
        self.assertFalse((self.root / "chunked-big.bin").exists())
        self.assertEqual(self.temp_leftovers(), [])

    def test_put_without_content_length_or_chunked_is_411(self):
        # Raw socket because http.client always adds Content-Length for PUT.
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(b"PUT /nolen.txt HTTP/1.1\r\nHost: localhost\r\n\r\n")
            response = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response += chunk
        self.assertTrue(response.startswith(b"HTTP/1.1 411"), response[:80])
        self.assertFalse((self.root / "nolen.txt").exists())

    def test_put_invalid_content_length_is_400(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(b"PUT /bad.txt HTTP/1.1\r\nHost: localhost\r\n"
                         b"Content-Length: nope\r\n\r\n")
            response = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                response += chunk
        self.assertTrue(response.startswith(b"HTTP/1.1 400"), response[:80])
        self.assertFalse((self.root / "bad.txt").exists())


# --------------------------------------------------------------------------
# MKCOL and DELETE
# --------------------------------------------------------------------------
class TestMkcolAndDelete(BaseServerTest):

    def test_mkcol(self):
        self.assertEqual(self.request("MKCOL", "/newdir")[0], 201)
        self.assertTrue((self.root / "newdir").is_dir())
        # Creating it again is a method-not-allowed conflict.
        status, headers, _ = self.request("MKCOL", "/newdir")
        self.assertEqual(status, 405)
        self.assertIn("MKCOL", headers.get("Allow"))
        self.assertEqual(self.request("MKCOL", "/newdir/")[0], 405)
        # Missing parent -> 409, nested creation is not implicit.
        self.assertEqual(self.request("MKCOL", "/a/b")[0], 409)
        self.assertFalse((self.root / "a").exists())
        # Existing file -> 405.
        self.write("file.txt", b"x")
        self.assertEqual(self.request("MKCOL", "/file.txt")[0], 405)
        # Request body is not supported -> 415 and no directory is created.
        self.assertEqual(self.request("MKCOL", "/withbody", body=b"<x/>")[0], 415)
        self.assertFalse((self.root / "withbody").exists())
        # Root already exists.
        self.assertEqual(self.request("MKCOL", "/")[0], 405)
        # New collection works with PUT afterwards (browser/WebDAV flow).
        self.assertEqual(self.request("PUT", "/newdir/file.txt", body=b"ok")[0], 201)
        self.assertEqual((self.root / "newdir" / "file.txt").read_bytes(), b"ok")

    def test_delete_file_and_directories(self):
        self.write("file.txt", b"x")
        status, _, body = self.request("DELETE", "/file.txt")
        self.assertEqual((status, body), (204, b""))
        self.assertFalse((self.root / "file.txt").exists())
        # Deleting a missing resource -> 404.
        self.assertEqual(self.request("DELETE", "/file.txt")[0], 404)

        (self.root / "empty").mkdir()
        self.assertEqual(self.request("DELETE", "/empty")[0], 204)
        self.assertFalse((self.root / "empty").exists())
        self.assertEqual(self.request("DELETE", "/empty")[0], 404)
        self.assertEqual(self.request("DELETE", "/empty/")[0], 404)

        self.write("full/child.txt", b"x")
        status, _, _ = self.request("DELETE", "/full")
        self.assertEqual(status, 409)
        self.assertTrue((self.root / "full" / "child.txt").exists())
        # Once emptied, the directory can be removed.
        self.assertEqual(self.request("DELETE", "/full/child.txt")[0], 204)
        self.assertEqual(self.request("DELETE", "/full")[0], 204)

        # The shared root can never be deleted.
        self.assertEqual(self.request("DELETE", "/")[0], 403)
        self.assertTrue(self.root.is_dir())


# --------------------------------------------------------------------------
# WebDAV: OPTIONS, PROPFIND, LOCK/UNLOCK
# --------------------------------------------------------------------------
class TestWebDAV(BaseServerTest):

    def test_options(self):
        status, headers, body = self.request("OPTIONS", "/")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertEqual(headers.get("Content-Length"), "0")
        dav = headers.get("DAV", "")
        self.assertIn("1", dav)
        self.assertIn("2", dav)
        allow = headers.get("Allow", "")
        for method in ("OPTIONS", "GET", "HEAD", "PUT", "DELETE", "MKCOL",
                       "PROPFIND", "LOCK", "UNLOCK"):
            self.assertIn(method, allow)

    def test_propfind_depth_one_root(self):
        self.write("a.txt", b"12345")
        self.write("b c.txt", b"x")
        self.write("sub/inner.txt", b"inner")

        status, headers, body = self.request("PROPFIND", "/", headers={"Depth": "1"})
        self.assertEqual(status, 207)
        self.assertIn("application/xml", headers.get("Content-Type"))
        responses = parse_multistatus(body)
        # Self plus direct children only (not the grandchild).
        self.assertEqual(set(responses), {"/", "/a.txt", "/b%20c.txt", "/sub/"})

        self.assertTrue(is_collection(responses["/"]))
        self.assertEqual(responses["/"].find(DAV + "displayname").text, "/")
        self.assertFalse(is_collection(responses["/a.txt"]))
        self.assertTrue(is_collection(responses["/sub/"]))
        self.assertEqual(responses["/a.txt"].find(DAV + "getcontentlength").text, "5")
        self.assertEqual(responses["/sub/"].find(DAV + "displayname").text, "sub")
        self.assertEqual(responses["/b%20c.txt"].find(DAV + "displayname").text, "b c.txt")
        for prop in responses.values():
            self.assertTrue(prop.find(DAV + "getlastmodified").text.endswith("GMT"))

    def test_propfind_depth_zero_and_default_depth(self):
        self.write("a.txt", b"abc")
        self.write("sub/inner.txt", b"inner")

        # Depth 0 on a directory: only the directory itself.
        status, _, body = self.request("PROPFIND", "/", headers={"Depth": "0"})
        self.assertEqual(status, 207)
        self.assertEqual(set(parse_multistatus(body)), {"/"})

        # Depth 0 on a file.
        status, _, body = self.request("PROPFIND", "/a.txt", headers={"Depth": "0"})
        self.assertEqual(status, 207)
        responses = parse_multistatus(body)
        self.assertEqual(set(responses), {"/a.txt"})
        self.assertEqual(responses["/a.txt"].find(DAV + "getcontentlength").text, "3")
        self.assertFalse(is_collection(responses["/a.txt"]))

        # Missing Depth header defaults to 1.
        status, _, body = self.request("PROPFIND", "/")
        self.assertEqual(status, 207)
        self.assertEqual(set(parse_multistatus(body)), {"/", "/a.txt", "/sub/"})

        # Depth 1 on a subdirectory.
        status, _, body = self.request("PROPFIND", "/sub/", headers={"Depth": "1"})
        self.assertEqual(status, 207)
        self.assertEqual(set(parse_multistatus(body)), {"/sub/", "/sub/inner.txt"})

        # Unknown Depth (including "infinity") is treated as 1.
        status, _, body = self.request("PROPFIND", "/", headers={"Depth": "infinity"})
        self.assertEqual(status, 207)
        self.assertEqual(set(parse_multistatus(body)), {"/", "/a.txt", "/sub/"})

    def test_propfind_href_quoting_and_xml_escaping(self):
        name = "my file & caf\u00e9 <1>.txt"
        self.write(name, b"data")

        status, _, body = self.request("PROPFIND", "/", headers={"Depth": "1"})
        self.assertEqual(status, 207)
        responses = parse_multistatus(body)
        expected_href = "/my%20file%20%26%20caf%C3%A9%20%3C1%3E.txt"
        self.assertIn(expected_href, responses)
        prop = responses[expected_href]
        self.assertEqual(prop.find(DAV + "displayname").text, name)
        self.assertEqual(prop.find(DAV + "getcontentlength").text, "4")

        # The href returned can be fetched directly.
        status, _, fetched = self.request("GET", expected_href)
        self.assertEqual((status, fetched), (200, b"data"))

    def test_propfind_missing_is_404(self):
        self.assertEqual(self.request("PROPFIND", "/nope", headers={"Depth": "1"})[0], 404)
        self.assertEqual(self.request("PROPFIND", "/nope/", headers={"Depth": "0"})[0], 404)

    def test_lock_and_unlock(self):
        self.write("doc.txt", b"hello")
        lock_body = (b'<?xml version="1.0" encoding="utf-8"?>'
                     b'<D:lockinfo xmlns:D="DAV:"><D:lockscope><D:exclusive/></D:lockscope>'
                     b'<D:locktype><D:write/></D:locktype>'
                     b'<D:owner><D:href>tester</D:href></D:owner></D:lockinfo>')
        status, headers, body = self.request(
            "LOCK", "/doc.txt", body=lock_body,
            headers={"Content-Type": "application/xml", "Timeout": "Second-3600",
                     "Depth": "0"})
        self.assertEqual(status, 200)
        self.assertIn("application/xml", headers.get("Content-Type"))
        token_header = headers.get("Lock-Token")
        self.assertIsNotNone(token_header)
        self.assertRegex(token_header, r"^<opaquelocktoken:[0-9a-f-]{36}>$")
        token = token_header.strip("<>")
        parsed = ET.fromstring(body)
        locktoken = parsed.find(".//" + DAV + "locktoken/" + DAV + "href")
        self.assertIsNotNone(locktoken)
        self.assertEqual(locktoken.text, token)
        self.assertIsNotNone(parsed.find(".//" + DAV + "lockdiscovery/" + DAV + "activelock"))
        # Locks are advisory: files stay readable and writable.
        self.assertEqual(self.request("GET", "/doc.txt")[0], 200)
        self.assertEqual(self.request("PUT", "/doc.txt", body=b"updated")[0], 204)

        # LOCK without a body also yields a token.
        status, headers, body = self.request("LOCK", "/doc.txt")
        self.assertEqual(status, 200)
        self.assertNotEqual(headers.get("Lock-Token"), token_header)

        # UNLOCK succeeds regardless of token (no lock enforcement).
        status, _, body = self.request("UNLOCK", "/doc.txt",
                                       headers={"Lock-Token": token_header})
        self.assertEqual((status, body), (204, b""))

    def test_method_not_allowed_and_truly_unknown_method(self):
        # A WebDAV-ish method we do not implement -> BaseHTTPRequestHandler 501.
        status, _, _ = self.request("COPY", "/x")
        self.assertEqual(status, 501)


# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
class TestAuth(BaseServerTest):
    PUBLIC = False
    USER = "alice"
    PASSWORD = "s3cret-pass"

    def auth(self, user=None, password=None):
        return {"Authorization": basic_auth(self.USER if user is None else user,
                                            self.PASSWORD if password is None else password)}

    def test_requests_without_credentials_get_401(self):
        self.write("secret.txt", b"classified")
        cases = [
            ("GET", "/", None), ("HEAD", "/", None), ("GET", "/secret.txt", None),
            ("PUT", "/new.txt", b"data"), ("DELETE", "/secret.txt", None),
            ("MKCOL", "/dir", None), ("PROPFIND", "/", None), ("OPTIONS", "/", None),
            ("LOCK", "/secret.txt", None), ("UNLOCK", "/secret.txt", None),
        ]
        for method, path, body in cases:
            headers = {"Depth": "1"} if method == "PROPFIND" else None
            status, resp_headers, resp_body = self.request(method, path, body=body,
                                                           headers=headers)
            self.assertEqual(status, 401, f"{method} {path}")
            self.assertTrue(resp_headers.get("WWW-Authenticate", "").startswith("Basic "),
                            f"{method} {path}")
            self.assertIn("quickshare", resp_headers.get("WWW-Authenticate", ""))
            if method == "GET" and path == "/":
                self.assertNotIn(b"secret.txt", resp_body)
                self.assertNotIn(b"classified", resp_body)
        # Nothing was created, deleted or modified by the rejected requests.
        self.assertEqual((self.root / "secret.txt").read_bytes(), b"classified")
        self.assertFalse((self.root / "new.txt").exists())
        self.assertFalse((self.root / "dir").exists())

    def test_bad_credentials_get_401(self):
        self.write("file.txt", b"x")
        bad_headers = [
            {"Authorization": self.auth(password="wrong")["Authorization"]},
            {"Authorization": self.auth(user="bob")["Authorization"]},
            {"Authorization": self.auth(user="", password="")["Authorization"]},
            {"Authorization": "Basic !!!not-base64!!!"},
            {"Authorization": "Basic " + base64.b64encode(b"nocolon").decode()},
            {"Authorization": "Bearer sometoken"},
            {"Authorization": "Basic"},
        ]
        for headers in bad_headers:
            status, resp_headers, _ = self.request("GET", "/", headers=headers)
            self.assertEqual(status, 401, headers)
            self.assertTrue(resp_headers.get("WWW-Authenticate", "").startswith("Basic "))

    def test_valid_credentials_allow_full_access(self):
        status, _, body = self.request("GET", "/", headers=self.auth())
        self.assertEqual(status, 200)
        self.assertIn(b'id="upload-form"', body)

        self.assertEqual(self.request("PUT", "/up.txt", body=b"uploaded",
                                      headers=self.auth())[0], 201)
        status, _, body = self.request("GET", "/up.txt", headers=self.auth())
        self.assertEqual((status, body), (200, b"uploaded"))
        self.assertEqual(self.request("GET", "/up.txt")[0], 401)
        self.assertEqual(self.request("HEAD", "/up.txt", headers=self.auth())[0], 200)

        status, _, body = self.request("PROPFIND", "/", headers={**self.auth(), "Depth": "1"})
        self.assertEqual(status, 207)
        self.assertEqual(set(parse_multistatus(body)), {"/", "/up.txt"})

        self.assertEqual(self.request("MKCOL", "/d", headers=self.auth())[0], 201)
        self.assertEqual(self.request("PUT", "/d/f.txt", body=b"x", headers=self.auth())[0], 201)
        self.assertEqual(self.request("DELETE", "/d/f.txt", headers=self.auth())[0], 204)
        self.assertEqual(self.request("DELETE", "/d", headers=self.auth())[0], 204)
        self.assertEqual(self.request("OPTIONS", "/", headers=self.auth())[0], 200)

    def test_username_with_colon_and_unicode_password(self):
        # Base64 of "user:with:colon:pässwörd" -> username "user", password "with:colon:pässwörd".
        self.start_server(public=False, user="usér", password="p:a ss w\u00f6rd")
        headers = {"Authorization": basic_auth("us\u00e9r", "p:a ss w\u00f6rd")}
        self.assertEqual(self.request("GET", "/", headers=headers)[0], 200)
        wrong = {"Authorization": basic_auth("us\u00e9r", "p:a ss word")}
        self.assertEqual(self.request("GET", "/", headers=wrong)[0], 401)


# --------------------------------------------------------------------------
# Helpers: credentials, Tailscale detection, URL formatting
# --------------------------------------------------------------------------
class TestHelpers(unittest.TestCase):

    def test_resolve_credentials(self):
        self.assertEqual(qs.resolve_credentials(True, "u", "p"), (None, None, False, False))

        user, password, gen_user, gen_pass = qs.resolve_credentials(False, None, None)
        self.assertEqual(user, "share")
        self.assertTrue(gen_user and gen_pass)
        self.assertGreaterEqual(len(password), 12)
        # URL-safe alphabet only and different on every call.
        self.assertRegex(password, r"^[A-Za-z0-9_-]+$")
        _, password2, _, _ = qs.resolve_credentials(False, None, None)
        self.assertNotEqual(password, password2)

        user, password, gen_user, gen_pass = qs.resolve_credentials(False, "alice", None)
        self.assertEqual((user, gen_user, gen_pass), ("alice", False, True))
        self.assertGreaterEqual(len(password), 12)
        self.assertEqual(qs.resolve_credentials(False, None, "pw")[:2], ("share", "pw"))
        self.assertEqual(qs.resolve_credentials(False, "alice", "pw"), ("alice", "pw", False, False))

    def test_format_url(self):
        self.assertEqual(qs.format_url("127.0.0.1", 8080), "http://127.0.0.1:8080/")
        self.assertEqual(qs.format_url("100.64.1.2", 9000), "http://100.64.1.2:9000/")
        self.assertEqual(qs.format_url("fd7a::1", 8080), "http://[fd7a::1]:8080/")

    def test_detect_tailscale_ip(self):
        ok = subprocess.CompletedProcess(["tailscale"], 0, stdout="100.101.102.103\n", stderr="")
        with mock.patch.object(qs.subprocess, "run", return_value=ok) as run:
            self.assertEqual(qs.detect_tailscale_ip(), "100.101.102.103")
            self.assertEqual(run.call_args[0][0], ["tailscale", "ip", "-4"])
        # Blank lines before the address are skipped.
        ok_blank = subprocess.CompletedProcess(["tailscale"], 0, stdout="\n  \n100.64.0.7\n", stderr="")
        with mock.patch.object(qs.subprocess, "run", return_value=ok_blank):
            self.assertEqual(qs.detect_tailscale_ip(), "100.64.0.7")
        # Non-zero exit, empty output, garbage output -> None.
        for result in (subprocess.CompletedProcess(["tailscale"], 1, stdout="", stderr="err"),
                       subprocess.CompletedProcess(["tailscale"], 0, stdout="", stderr=""),
                       subprocess.CompletedProcess(["tailscale"], 0, stdout="not-an-ip\n", stderr="")):
            with mock.patch.object(qs.subprocess, "run", return_value=result):
                self.assertIsNone(qs.detect_tailscale_ip())
        # Missing binary / timeout -> None.
        for error in (FileNotFoundError("tailscale"), subprocess.TimeoutExpired(["tailscale"], 3)):
            with mock.patch.object(qs.subprocess, "run", side_effect=error):
                self.assertIsNone(qs.detect_tailscale_ip())

    def test_parse_range_header_unit(self):
        self.assertIsNone(qs.parse_range_header(None, 10))
        self.assertEqual(qs.parse_range_header("bytes=0-0", 10), (0, 0))
        self.assertEqual(qs.parse_range_header("bytes=2-", 10), (2, 9))
        self.assertEqual(qs.parse_range_header("bytes=-3", 10), (7, 9))
        self.assertEqual(qs.parse_range_header("bytes=-50", 10), (0, 9))
        self.assertEqual(qs.parse_range_header("bytes=8-20", 10), (8, 9))
        self.assertEqual(qs.parse_range_header("bytes=10-", 10), "unsatisfiable")
        self.assertIsNone(qs.parse_range_header("bytes=0-1,3-4", 10))
        self.assertIsNone(qs.parse_range_header("bytes=x-y", 10))


# --------------------------------------------------------------------------
# Idle timeout
# --------------------------------------------------------------------------
class TestIdleTimeout(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="quickshare-idle-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def test_idle_monitor_shuts_down_server_and_releases_port(self):
        server = qs.create_server(self.root, bind="127.0.0.1", port=0, public=True,
                                  idle_timeout=0.3, quiet=True)
        port = server.server_address[1]
        serving = threading.Thread(target=server.serve_forever,
                                   kwargs={"poll_interval": 0.05}, daemon=True)
        serving.start()
        stop_event = threading.Event()
        started = time.monotonic()
        try:
            monitor = qs.start_idle_monitor(server, stop_event)
            self.assertIsNotNone(monitor)
            monitor.join(timeout=5)
            self.assertFalse(monitor.is_alive(), "idle monitor did not finish")
            serving.join(timeout=5)
            self.assertFalse(serving.is_alive(), "serve_forever did not stop after idle shutdown")
            elapsed = time.monotonic() - started
            self.assertGreaterEqual(elapsed, 0.25)
            self.assertLess(elapsed, 5)
        finally:
            stop_event.set()
            server.server_close()
        # The listening port is free again once the server is closed.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", port))

    def test_disabled_idle_monitor_returns_none(self):
        server = qs.create_server(self.root, bind="127.0.0.1", port=0, public=True,
                                  idle_timeout=0, quiet=True)
        try:
            self.assertIsNone(qs.start_idle_monitor(server, threading.Event()))
        finally:
            server.server_close()

    def test_monitor_stops_when_event_set_and_requests_refresh_activity(self):
        server = qs.create_server(self.root, bind="127.0.0.1", port=0, public=True,
                                  idle_timeout=0.25, quiet=True)
        server.touch()
        self.assertLess(server.idle_seconds(), 0.1)
        stop_event = threading.Event()
        monitor = qs.start_idle_monitor(server, stop_event)
        stop_event.set()
        monitor.join(timeout=5)
        self.assertFalse(monitor.is_alive())
        try:
            # Stopping the monitor early must NOT have requested shutdown, and
            # a real request must move last_activity forward.
            before = server.last_activity
            time.sleep(0.05)
            server.touch()
            self.assertGreater(server.last_activity, before)
        finally:
            server.server_close()


# --------------------------------------------------------------------------
# CLI end-to-end tests (subprocess with --port 0, cleaned up afterwards)
# --------------------------------------------------------------------------
class TestCLI(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="quickshare-cli-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "hello.txt").write_bytes(b"hello from cli")

    def run_cli(self, *args, timeout=15):
        return subprocess.run([sys.executable, str(SCRIPT_PATH), *args],
                              capture_output=True, text=True, timeout=timeout)

    def start_cli(self, *args):
        """Launch the CLI, read startup output, return (proc, lines, port)."""
        proc = subprocess.Popen(
            [str(SCRIPT_PATH), *args, str(self.root)],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        lines = []
        line_queue = queue.Queue()

        def _reader():
            try:
                for line in proc.stdout:
                    line_queue.put(line.rstrip("\n"))
            finally:
                line_queue.put(None)

        reader = threading.Thread(target=_reader, daemon=True)
        reader.start()

        def _cleanup():
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            reader.join(timeout=2)
            if proc.stdout:
                proc.stdout.close()

        self.addCleanup(_cleanup)

        # Wait for the Local URL line that announces the (ephemeral) port.
        port = None
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                line = line_queue.get(timeout=max(0.05, deadline - time.monotonic()))
            except queue.Empty:
                break
            if line is None:
                break
            lines.append(line)
            match = re.search(r"^Local URL:\s+http://127\.0\.0\.1:(\d+)/$", line)
            if match:
                port = int(match.group(1))
                break
        if port is None:
            proc.poll()
            self.fail(f"CLI did not print a Local URL; output={lines!r} rc={proc.returncode}")

        # Keep collecting remaining lines in the background.
        def _drain():
            for line in iter(line_queue.get, None):
                lines.append(line)

        threading.Thread(target=_drain, daemon=True).start()
        return proc, lines, port

    def test_help(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage: quickshare", result.stdout)
        for flag in ("--bind", "--port", "--user", "--password", "--public",
                     "--idle-timeout", "--max-upload-mb", "--help", "--version", "DIR"):
            self.assertIn(flag, result.stdout)
        # Also runnable directly through the shebang + executable bit.
        self.assertTrue(os.access(SCRIPT_PATH, os.X_OK))
        direct = subprocess.run([str(SCRIPT_PATH), "--help"], capture_output=True, text=True, timeout=15)
        self.assertEqual(direct.returncode, 0)
        self.assertIn("usage: quickshare", direct.stdout)

    def test_version(self):
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), f"quickshare {qs.VERSION}")

    def test_invalid_arguments_exit_with_usage_error(self):
        missing = self.run_cli("--bind", "127.0.0.1", "--port", "0", "/nonexistent/quickshare-dir")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("not a directory", missing.stderr)
        bad_port = self.run_cli("--port", "70000")
        self.assertEqual(bad_port.returncode, 2)
        self.assertIn("--port", bad_port.stderr)
        bad_idle = self.run_cli("--idle-timeout", "-1")
        self.assertEqual(bad_idle.returncode, 2)
        bad_size = self.run_cli("--max-upload-mb", "-5")
        self.assertEqual(bad_size.returncode, 2)

    def test_public_server_startup_upload_and_clean_sigterm(self):
        proc, lines, port = self.start_cli("--bind", "127.0.0.1", "--port", "0",
                                           "--public", "--idle-timeout", "0")
        text = "\n".join(lines)
        self.assertIn("Root:", text)
        self.assertRegex(text, r"Local URL:\s+http://127\.0\.0\.1:\d+/")
        self.assertIn("Auth:", text)
        self.assertIn("public", text)
        self.assertIn("Idle timeout:  disabled", text)
        self.assertNotIn("Password:", text)
        self.assertGreater(port, 0)

        # Real HTTP traffic against the CLI-spawned server.
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET", "/")
            resp = conn.getresponse()
            page = resp.read()
            self.assertEqual(resp.status, 200)
            self.assertIn(b"hello.txt", page)

            conn.request("PUT", "/from-cli.txt", body=b"cli upload")
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 201)
        finally:
            conn.close()
        self.assertEqual((self.root / "from-cli.txt").read_bytes(), b"cli upload")

        # SIGTERM must lead to a clean, prompt exit and release the port.
        proc.terminate()
        self.assertEqual(proc.wait(timeout=5), 0)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", port))
        _ = text

    def test_auth_mode_generates_and_prints_credentials(self):
        proc, lines, port = self.start_cli("--bind", "127.0.0.1", "--port", "0",
                                           "--idle-timeout", "0")
        text = "\n".join(lines)
        self.assertIn("HTTP Basic", text)
        user_match = re.search(r"^User:\s+(\S+)$", text, re.MULTILINE)
        pass_match = re.search(r"^Password:\s+(\S+)$", text, re.MULTILINE)
        self.assertIsNotNone(user_match, text)
        self.assertIsNotNone(pass_match, text)
        user, password = user_match.group(1), pass_match.group(1)
        self.assertEqual(user, "share")
        self.assertGreaterEqual(len(password), 12)
        self.assertRegex(password, r"^[A-Za-z0-9_-]+$")
        # No credentials embedded in the URLs.
        self.assertNotIn(password, "\n".join(l for l in lines if "URL:" in l))

        # Without credentials -> 401; with the printed credentials -> 200.
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET", "/")
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 401)
            self.assertTrue(resp.getheader("WWW-Authenticate", "").startswith("Basic "))

            conn.request("GET", "/", headers={"Authorization": basic_auth(user, password)})
            resp = conn.getresponse()
            body = resp.read()
            self.assertEqual(resp.status, 200)
            self.assertIn(b"hello.txt", body)
        finally:
            conn.close()

        proc.terminate()
        self.assertEqual(proc.wait(timeout=5), 0)

    def test_auth_mode_custom_credentials(self):
        proc, lines, port = self.start_cli("--bind", "127.0.0.1", "--port", "0",
                                           "--user", "bob", "--password", "hunter2",
                                           "--idle-timeout", "0")
        text = "\n".join(lines)
        self.assertIn("User:          bob", text)
        self.assertIn("Password:      hunter2", text)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET", "/", headers={"Authorization": basic_auth("bob", "hunter2")})
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 200)
        finally:
            conn.close()
        proc.terminate()
        self.assertEqual(proc.wait(timeout=5), 0)

    def test_idle_timeout_shuts_down_cli_server(self):
        proc, lines, port = self.start_cli("--bind", "127.0.0.1", "--port", "0",
                                           "--public", "--idle-timeout", "0.4")
        text = "\n".join(lines)
        self.assertIn("Idle timeout:  0.4s", text)
        # The process should exit on its own shortly after the idle period.
        self.assertEqual(proc.wait(timeout=6), 0)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", port))

    def test_upload_limit_cli_flag(self):
        proc, lines, port = self.start_cli("--bind", "127.0.0.1", "--port", "0",
                                           "--public", "--idle-timeout", "0",
                                           "--max-upload-mb", "0.001")  # ~1048 bytes
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("PUT", "/small.bin", body=b"x" * 100)
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 201)

            conn.request("PUT", "/big.bin", body=b"x" * 5000)
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 413)
        finally:
            conn.close()
        self.assertFalse((self.root / "big.bin").exists())
        proc.terminate()
        self.assertEqual(proc.wait(timeout=5), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
