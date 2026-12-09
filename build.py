"""Build the exact allowlisted application; refuses to overwrite an existing artifact."""
import argparse
import io
import pathlib
import zipfile

FILES = ("__main__.py", "cli.py", "workspace_discovery.py")


def package(root):
    """Return the deterministic application bytes: fixed timestamps, permissions and member order.

    Members are stored uncompressed because deflate output depends on the zlib build
    (Python 3.14+ on Windows uses zlib-ng), which would make the bytes vary by Python version.
    """
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as z:
        for name in (*FILES, "LICENSE"):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            source = root / name if name == "LICENSE" else root / "src" / name
            z.writestr(info, source.read_bytes())
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=pathlib.Path)
    args = parser.parse_args()
    payload = package(pathlib.Path(__file__).resolve().parent)
    try:
        stream = args.output.open("xb")
    except FileExistsError:
        parser.exit(2, f"build.py: error: {args.output} already exists; choose a new output path\n")
    except OSError as exc:
        parser.exit(2, f"build.py: error: cannot write {args.output}: {exc.strerror or exc}\n")
    try:
        with stream:
            stream.write(payload)
    except OSError as exc:
        args.output.unlink(missing_ok=True)  # created by this run via "xb"; never leave a partial artifact
        parser.exit(2, f"build.py: error: cannot write {args.output}: {exc.strerror or exc}\n")
    print(args.output)


if __name__ == "__main__":
    main()
