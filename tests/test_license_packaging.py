import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


class LicensePackaging(unittest.TestCase):
    def test_application_carries_license(self):
        with tempfile.TemporaryDirectory() as td:
            app = pathlib.Path(td) / "application.pyz"
            subprocess.run([sys.executable, "-I", "-B", str(ROOT / "build.py"), str(app)], check=True, capture_output=True, timeout=30)
            with zipfile.ZipFile(app) as package:
                self.assertEqual(package.read("LICENSE"), (ROOT / "LICENSE").read_bytes())
            result = subprocess.run([sys.executable, "-I", "-B", str(app), "--version"], check=True, capture_output=True, timeout=30)
            self.assertEqual(result.stdout.strip(), b"1.0.0")

    def test_packaged_members_use_lf_line_endings(self):
        # The application hash must not depend on the checkout's core.autocrlf setting.
        with tempfile.TemporaryDirectory() as td:
            app = pathlib.Path(td) / "application.pyz"
            subprocess.run([sys.executable, "-I", "-B", str(ROOT / "build.py"), str(app)], check=True, capture_output=True, timeout=30)
            with zipfile.ZipFile(app) as package:
                for name in package.namelist():
                    self.assertNotIn(b"\r", package.read(name), name)

    def test_members_are_stored_uncompressed(self):
        # Deflate output differs between zlib builds (Python 3.14+ on Windows uses zlib-ng),
        # so only stored members give the same application bytes on every supported Python.
        with tempfile.TemporaryDirectory() as td:
            app = pathlib.Path(td) / "application.pyz"
            subprocess.run([sys.executable, "-I", "-B", str(ROOT / "build.py"), str(app)], check=True, capture_output=True, timeout=30)
            with zipfile.ZipFile(app) as package:
                for info in package.infolist():
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED, info.filename)

    def test_builder_reports_unwritable_output_without_traceback(self):
        with tempfile.TemporaryDirectory() as td:
            app = pathlib.Path(td) / "missing-parent" / "application.pyz"
            result = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "build.py"), str(app)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertIn(b"cannot write", result.stderr)
            self.assertFalse(app.parent.exists())

    def test_builder_refuses_existing_output_without_traceback(self):
        with tempfile.TemporaryDirectory() as td:
            app = pathlib.Path(td) / "existing.pyz"
            app.write_bytes(b"keep")
            result = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "build.py"), str(app)], capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"Traceback", result.stderr)
            self.assertIn(b"already exists", result.stderr)
            self.assertEqual(app.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()