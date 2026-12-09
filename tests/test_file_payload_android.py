# tests/test_file_payload_android.py

import base64
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus_ui.file_payload import (
    MAX_DOC_BYTES,
    MAX_IMAGE_BYTES,
    _read_android_uri,
    build_chat_attachments,
    load_attachment_bytes,
)


class FakeStream:
    def __init__(self, data):
        self.data = data
        self.offset = 0
        self.closed = False

    def read(self, buffer):
        if self.offset >= len(self.data):
            return -1
        chunk = self.data[self.offset:self.offset + len(buffer)]
        for index, value in enumerate(chunk):
            buffer[index] = value if value < 128 else value - 256
        self.offset += len(chunk)
        return len(chunk)

    def close(self):
        self.closed = True


class FakeOutput:
    def __init__(self):
        self.data = bytearray()

    def write(self, buffer, offset, count):
        self.data.extend((int(buffer[i]) & 0xFF) for i in range(offset, offset + count))

    def toByteArray(self):
        return bytes(self.data)

    def close(self):
        pass


class FakeResolver:
    def __init__(self, data):
        self.stream = FakeStream(data)

    def openInputStream(self, _uri):
        return self.stream


class TestAndroidAttachmentPayload(unittest.TestCase):
    def fake_jnius(self, data):
        resolver = FakeResolver(data)

        class FakeActivity:
            def getContentResolver(self):
                return resolver

        class FakePythonActivity:
            mActivity = FakeActivity()

        class FakeUri:
            @staticmethod
            def parse(value):
                return value

        def autoclass(name):
            return {
                "org.kivy.android.PythonActivity": FakePythonActivity,
                "android.net.Uri": FakeUri,
                "java.io.ByteArrayOutputStream": FakeOutput,
            }[name]

        fake = types.ModuleType("jnius")
        fake.autoclass = autoclass
        fake.jarray = types.SimpleNamespace(zeros=lambda size, _kind: [0] * size)
        return fake, resolver

    def test_android_content_uri_reads_real_bytes(self):
        payload = b"\x89PNG\r\n\x1a\nreal-image-data"
        fake, resolver = self.fake_jnius(payload)
        with patch.dict(sys.modules, {"jnius": fake}):
            actual = _read_android_uri("content://provider/document/1", MAX_IMAGE_BYTES)
        self.assertEqual(actual, payload)
        self.assertTrue(resolver.stream.closed)

    def test_android_content_uri_is_bounded(self):
        payload = b"x" * (MAX_DOC_BYTES + 100)
        fake, _resolver = self.fake_jnius(payload)
        with patch.dict(sys.modules, {"jnius": fake}):
            actual = _read_android_uri("content://provider/document/2", MAX_DOC_BYTES)
        self.assertEqual(len(actual), MAX_DOC_BYTES + 1)

    def test_local_file_is_bounded_and_base64_encoded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "note.txt"
            path.write_bytes(b"hello from file")
            payload, errors = build_chat_attachments(
                [{"name": "note.txt", "path": str(path), "mime": "text/plain"}]
            )
        self.assertEqual(errors, [])
        self.assertEqual(len(payload), 1)
        self.assertEqual(base64.b64decode(payload[0]["data_base64"]), b"hello from file")

    def test_large_local_document_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "big.txt"
            path.write_bytes(b"x" * (MAX_DOC_BYTES + 10))
            payload, errors = build_chat_attachments(
                [{"name": "big.txt", "path": str(path), "mime": "text/plain"}]
            )
        self.assertEqual(payload, [])
        self.assertIn("Za duży plik", errors[0])

    def test_file_uri_uses_local_file_path(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "file.txt"
            path.write_bytes(b"file uri content")
            uri = path.as_uri()
            self.assertEqual(load_attachment_bytes({"path": uri, "mime": "text/plain"}), b"file uri content")


if __name__ == "__main__":
    unittest.main()
