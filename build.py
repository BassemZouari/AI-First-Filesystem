"""Build the exact allowlisted application; refuses to overwrite an existing artifact."""
import argparse
import pathlib
import zipfile

FILES = ("__main__.py", "cli.py", "workspace_discovery.py")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=pathlib.Path);args=p.parse_args()
    root=pathlib.Path(__file__).resolve().parent
    with args.output.open("xb") as stream:
        with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for name in (*FILES, "LICENSE"):
                info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16
                source = root / name if name == "LICENSE" else root / "src" / name
                z.writestr(info,source.read_bytes())
    print(args.output)

if __name__=="__main__":main()