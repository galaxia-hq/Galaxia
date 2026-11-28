"""The shared files' files that are not edited but shown (livedocs.about, galaxia.docs.about): what each is -- an image,
a PDF, a sound, a video, text, or none of these -- by its name and its first bytes. (An editor that shows them,
galaxia-fileedit, is a library of its own, with its own tests.)"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.server import livedocs  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + bytes(range(200))


class AboutTest(unittest.TestCase):
    """What a file is opened as."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.realpath(self.tmp.name)

    def file(self, name: str, body: bytes) -> str:
        p = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(body)
        return p

    def about(self, name: str, body: bytes) -> dict:
        return livedocs.about(self.file(name, body), self.root)

    def test_by_its_name(self):
        for name, kind, kind_type in (("a.png", "image", "image/png"), ("a.JPG", "image", "image/jpeg"),
                                      ("a.pdf", "pdf", "application/pdf"), ("a.wav", "audio", "audio/wav"),
                                      ("a.mov", "video", "video/quicktime"), ("a.webm", "video", "video/webm")):
            got = self.about(name, b"\0\1\2\3binary")
            self.assertEqual((got["kind"], got["type"], got["text"]), (kind, kind_type, False), name)

    def test_by_its_first_bytes_without_a_name_that_says(self):
        self.assertEqual(self.about("figure", PNG)["kind"], "image")
        got = self.about("build/out", b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
        self.assertEqual((got["kind"], got["type"]), ("pdf", "application/pdf"))
        self.assertEqual(self.about("pic.dat", b"RIFF\0\0\0\0WEBPVP8 ")["type"], "image/webp")

    def test_text_is_text_and_served_as_plain_text(self):
        for name in ("a.html", "a.py", "a.ts", "README", "empty.txt"):        # .ts: TypeScript, not a video
            got = self.about(name, b"" if name == "empty.txt" else b"<script>alert(1)</script>\n")
            self.assertEqual((got["kind"], got["type"], got["text"]), ("text", "text/plain; charset=utf-8", True), name)

    def test_an_svg_is_an_image_and_its_text_can_be_edited(self):
        got = self.about("d.svg", b'<svg xmlns="http://www.w3.org/2000/svg"/>')
        self.assertEqual((got["kind"], got["type"], got["text"]), ("image", "image/svg+xml", True))

    def test_named_as_an_image_but_text_is_text(self):
        got = self.about("plot.png", b"version https://git-lfs.github.com/spec/v1\noid sha256:4d7a\nsize 12345\n")
        self.assertEqual((got["kind"], got["text"]), ("text", True))           # a Git LFS pointer

    def test_anything_else_is_a_file(self):
        self.assertEqual(self.about("a.zip", b"PK\3\4\0\0rest")["kind"], "file")
        self.assertEqual(self.about("latin.txt", "café\n".encode("latin-1"))["kind"], "file")
        got = self.about("bytes.bin", bytes(range(256)))
        self.assertEqual((got["kind"], got["type"], got["text"]), ("file", "application/octet-stream", False))

    def test_text_too_large_to_edit(self):
        with mock.patch.object(livedocs, "MAX_BYTES", 100):
            got = self.about("big.log", b"a line\n" * 50)
        self.assertEqual((got["kind"], got["text"], got["max"], got["size"]), ("text", False, 100, 350))

    def test_a_character_cut_at_the_end_of_what_is_looked_at_is_still_text(self):
        body = b"a" * (livedocs.SNIFF - 1) + "é".encode() + b"more\n"
        self.assertEqual(self.about("cut.txt", body)["kind"], "text")

    def test_its_size_time_and_real_path(self):
        p = self.file("real.png", PNG)
        link = os.path.join(self.root, "link.png")
        os.symlink(p, link)
        got = livedocs.about(link, self.root)
        self.assertEqual((got["path"], got["real"], got["name"], got["size"]), (link, p, "link.png", len(PNG)))
        self.assertAlmostEqual(got["mtime"], os.stat(p).st_mtime)

    def test_what_is_refused(self):
        with self.assertRaisesRegex(livedocs.DocError, "does not exist"):
            livedocs.about(os.path.join(self.root, "none.png"), self.root)
        with self.assertRaisesRegex(livedocs.DocError, "is not a file"):
            livedocs.about(self.root, self.root)
        with self.assertRaisesRegex(livedocs.DocError, "is not under"):
            livedocs.about("/etc/hosts", self.root)


if __name__ == "__main__":
    unittest.main()
