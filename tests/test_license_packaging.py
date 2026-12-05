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
            app = pathlib.Path(td) / "preview.pyz"
            subprocess.run([sys.executable, "-I", "-B", str(ROOT / "build.py"), str(app)], check=True, capture_output=True, timeout=30)
            with zipfile.ZipFile(app) as package:
                self.assertEqual(package.read("LICENSE"), (ROOT / "LICENSE").read_bytes())
            result = subprocess.run([sys.executable, "-I", "-B", str(app), "--version"], check=True, capture_output=True, timeout=30)
            self.assertEqual(result.stdout.strip(), b"0.1.0-preview.1")

    def test_packaged_members_use_lf_line_endings(self):
        # The application hash must not depend on the checkout's core.autocrlf setting.
        with tempfile.TemporaryDirectory() as td:
            app = pathlib.Path(td) / "preview.pyz"
            subprocess.run([sys.executable, "-I", "-B", str(ROOT / "build.py"), str(app)], check=True, capture_output=True, timeout=30)
            with zipfile.ZipFile(app) as package:
                for name in package.namelist():
                    self.assertNotIn(b"\r", package.read(name), name)


if __name__ == "__main__":
    unittest.main()