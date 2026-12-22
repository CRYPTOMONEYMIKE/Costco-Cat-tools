import base64, http.server, io, json, os, sys, tempfile, threading, unittest, contextlib, functools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import host_graphic as hg

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_fixtures", "x_scan")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def call(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = hg.main(argv)
    return rc, json.loads(buf.getvalue())


class T(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self._host = hg.HOST_DIR
        hg.HOST_DIR = os.path.join(self.td.name, "hosted")

    def tearDown(self):
        hg.HOST_DIR = self._host
        self.td.cleanup()

    def test_prep_builds_locked_call(self):
        f = os.path.join(self.td.name, "g.png"); open(f, "wb").write(PNG)
        rc, out = call(["prep", f])
        self.assertEqual(rc, 0)
        a = out["mcp_call"]["arguments"]
        self.assertEqual(out["mcp_call"]["namespace"], "user-Wix-mcp")
        self.assertEqual(out["mcp_call"]["toolName"], "UploadImageToWixSite")
        self.assertEqual(a["siteId"], "b9b91998-58ae-4af4-8eb6-8ee821d1fbdb")  # Costco Cat only
        self.assertTrue(a["imageBase64"].startswith("$file:/"))
        b64 = a["imageBase64"][len("$file:"):]
        self.assertEqual(base64.b64decode(open(b64).read()), PNG)
        self.assertEqual(a["mimeType"], "image/png")

    def test_prep_rejects_non_image(self):
        f = os.path.join(self.td.name, "x.txt"); open(f, "w").write("hello")
        rc, out = call(["prep", f])
        self.assertEqual(rc, 2)

    def test_extract_url_from_real_result(self):
        url = hg.extract_url(open(os.path.join(FIX, "wix_upload_result.txt")).read())
        self.assertEqual(url, "https://static.wixstatic.com/media/9d1798_1f4fffc71d3c4e48b8ad314279747f2c~mv2.png")

    def test_verify_against_local_server(self):
        root = os.path.join(self.td.name, "srv"); os.makedirs(root)
        open(os.path.join(root, "a.png"), "wb").write(PNG)
        open(os.path.join(root, "b.png"), "wb").write(PNG + b"x")
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=root)
        h.log_message = lambda *a, **k: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        local = os.path.join(self.td.name, "local.png"); open(local, "wb").write(PNG)
        # verify() requires https in production; exercise the download/compare path directly
        code, ctype, _ = hg.download(f"http://127.0.0.1:{port}/a.png", local + ".d")
        self.assertEqual(code, 200); self.assertTrue(ctype.startswith("image/png"))
        self.assertEqual(hg.sha256(local + ".d"), hg.sha256(local))
        hg.download(f"http://127.0.0.1:{port}/b.png", local + ".e")
        self.assertNotEqual(hg.sha256(local + ".e"), hg.sha256(local))
        srv.shutdown()
        rc, out = call(["verify", "--file", local, "--url", f"http://127.0.0.1:{port}/a.png", "--no-ledger"])
        self.assertEqual(rc, 2)  # non-https refused


if __name__ == "__main__":
    unittest.main()
