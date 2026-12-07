"""Verify or reproduce the pinned, self-hosted Pyodide core (no online wheels).

Run with --download to restore missing/changed assets from the pinned HTTPS
release. The regular check is offline and fails if a checksum differs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "static/vendor/pyodide"
VERSION = "0.29.3"
BASE = f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/"
FILES = {
    "pyodide.js": (18597, "718d40f1c015dd25ec724cc8fc4e2325d6a45a92ae225121ff6953f224a16f72"),
    "pyodide.asm.js": (1074322, "1263f02b5b26099b96112378156f242dd98b39a8201ba7765e5fe3d455c5ce91"),
    "pyodide.asm.wasm": (8647684, "e2f4ee75b325e35eb31bfb8c613d4dd5098f5502c156a97847686875b5025480"),
    "python_stdlib.zip": (2423989, "4298b6ee445cb724c3973437da47789752b9e6ff4e26619026b283ec801fc46b"),
    "pyodide-lock.json": (120010, "3256ffc76388de0e37f4b34d42ab484268d1afc675179ff97b2a5bb14f84ccac"),
    "PYTHON-LICENSE.txt": (13809, "78b12c3a81360b357002334f0e70ea0e92eebf7a9b358805c03c48484945f3bb"),
    "LICENSE": (16725, "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5"),
}


def source_url(name):
    if name == "PYTHON-LICENSE.txt":
        return "https://raw.githubusercontent.com/python/cpython/v3.13.2/LICENSE"
    return f"https://raw.githubusercontent.com/pyodide/pyodide/{VERSION}/LICENSE" if name == "LICENSE" else BASE + name


def valid(content, expected):
    size, digest = expected
    return len(content) == size and hashlib.sha256(content).hexdigest() == digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Restore assets from pinned HTTPS sources and verify SHA256")
    args = parser.parse_args()
    TARGET.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        destination = TARGET / name
        content = destination.read_bytes() if destination.is_file() else b""
        if not valid(content, expected) and args.download:
            with urllib.request.urlopen(source_url(name), timeout=90) as response:
                content = response.read(expected[0] + 1)
            if not valid(content, expected):
                raise SystemExit(f"Checksum/size mismatch for {name}; refusing to install it.")
            temporary = destination.with_suffix(destination.suffix + ".tmp")
            temporary.write_bytes(content)
            temporary.replace(destination)
        if not valid(content, expected):
            raise SystemExit(f"Missing/changed pinned asset {name}. Restore with: python scripts/vendor_python.py --download")
    manifest = {"version": VERSION, "license": "MPL-2.0; Python retains its standard-library licenses",
                "source": f"https://github.com/pyodide/pyodide/releases/tag/{VERSION}",
                "files": {name: {"bytes": size, "sha256": digest, "url": source_url(name)}
                          for name, (size, digest) in FILES.items()}}
    (TARGET / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Verified Pyodide {VERSION}: {len(FILES)} pinned self-hosted files, {sum(v[0] for v in FILES.values()):,} bytes. No NumPy/package CDN is used.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
