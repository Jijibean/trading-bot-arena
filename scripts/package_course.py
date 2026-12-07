"""Build the minimal course deployment archive; no secrets or local data.

The archive hash is used by Terraform's private artifact object and boot-time
integrity check. File metadata is normalized for reproducible packaging.
"""

import argparse
import gzip
import hashlib
import io
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
STATIC_FILES = {"index.html", "workspace.html", "guide.html", "style.css", "arena.js", "bot-worker.js", "runner.py"}


def source_files():
    relative = ["main.py", "Dockerfile", ".dockerignore", "compose.yaml", "compose.aws.yaml",
                "requirements-runtime.txt", "requirements-dev.txt", "Makefile", "package.json", "package-lock.json", "frontend/editor.js", "scripts/build_editor.mjs", "scripts/check_stack.py",
                "scripts/package_course.py", "scripts/local_server.py", "scripts/vendor_python.py", "scripts/check_aws_monitoring.py", ".github/workflows/ci.yml"]
    if (ROOT / "README.md").is_file():
        relative.append("README.md")
    relative.extend(str(p.relative_to(ROOT)) for p in (ROOT / "arena").glob("*.py"))
    relative.extend("static/" + name for name in STATIC_FILES)
    relative.extend(str(path.relative_to(ROOT)) for path in (ROOT / "static/vendor").rglob("*") if path.is_file())
    relative.extend(str(p.relative_to(ROOT)) for p in (ROOT / "monitoring").rglob("*")
                    if p.is_file() and p.suffix in {".yml", ".yaml", ".json"})
    for name in sorted(set(relative)):
        path = ROOT / name
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"Missing or unsafe course source file: {name}")
        yield name, path


def package(destination):
    destination = Path(destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = io.BytesIO()
    names = []
    with tarfile.open(fileobj=payload, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for name, path in source_files():
            data = path.read_bytes()
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            info.uid = info.gid = 0
            archive.addfile(info, io.BytesIO(data))
            names.append(name)
    with destination.open("wb") as output:
        with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as compressed:
            compressed.write(payload.getvalue())
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    destination.with_suffix(destination.suffix + ".sha256").write_text(f"{digest}  {destination.name}\n")
    return destination, digest, names


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(ROOT / "artifacts/arena-course.tar.gz"))
    args = parser.parse_args()
    target, sha, members = package(args.output)
    print(f"Course artifact: {target}")
    print(f"SHA256: {sha}")
    print(f"Included {len(members)} files; excluded local data, credentials, Git history, tests.")
