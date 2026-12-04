#!/usr/bin/env python3
"""Package the tested right-only BLE RPC experiment and a replay-checked patch."""
from pathlib import Path
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
OUT = PROJECT / "deliverables"
OUT.mkdir(parents=True, exist_ok=True)


def git(*args, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=check, capture_output=True).stdout


def main():
    tracked = git("diff", "--binary", "HEAD")
    untracked = git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")
    patch = tracked
    for raw in untracked:
        if raw:
            name = raw.decode()
            result = subprocess.run(["git", "diff", "--no-index", "--binary", "--", "/dev/null", name],
                                    cwd=ROOT, capture_output=True)
            if result.returncode not in (0, 1):
                raise RuntimeError(result.stderr.decode())
            patch += result.stdout
    paths = sorted(set(p.decode() for p in git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split(b"\0") if p))
    sources = {p: (ROOT / p).read_bytes() for p in paths if (ROOT / p).is_file()}
    scratch = Path.home() / ".hermes/cache/scratch"
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        clean = Path(temp)
        with tarfile.open(fileobj=io.BytesIO(git("archive", "HEAD"))) as archive:
            archive.extractall(clean, filter="data")
        for args in (["git", "apply", "--check", "-"], ["git", "apply", "-"]):
            result = subprocess.run(args, cwd=clean, input=patch, capture_output=True)
            if result.returncode:
                raise RuntimeError(result.stderr.decode())
        for name, content in sources.items():
            if (clean / name).read_bytes() != content:
                raise AssertionError("Patch/source mismatch: " + name)
    patch_name = "charybdis-dya-studio-ble-response-test.patch"
    (OUT / patch_name).write_bytes(patch)
    right_name = "charybdis_right-ble-response-test.uf2"
    shutil.copy2(ROOT / "dist/charybdis_right.uf2", OUT / right_name)
    verification = json.loads((PROJECT / "logs/ble-response-test-verification.json").read_text())
    assert verification["result"] == "PASS"
    assert hashlib.sha256((OUT / right_name).read_bytes()).hexdigest() == verification["artifacts"]["charybdis_right.uf2"]["sha256"]
    entries = {"source/" + name: data for name, data in sources.items()}
    entries.update({
        "firmware/" + right_name: (OUT / right_name).read_bytes(),
        "rollback/charybdis_right-combo-timeout-fixed.uf2": (OUT / "pre-ble-response-test/charybdis_right.uf2").read_bytes(),
        patch_name: patch,
        "README.ko.md": (ROOT / "README_BLE_RESPONSE_TEST.ko.md").read_bytes(),
        "verification.json": (PROJECT / "logs/ble-response-test-verification.json").read_bytes(),
        "build.log": (PROJECT / "logs/ble-response-test-build.log").read_bytes(),
    })
    checksums = {name: hashlib.sha256(data).hexdigest() for name, data in entries.items()}
    entries["SHA256SUMS"] = "".join(f"{sha}  {name}\n" for name, sha in sorted(checksums.items())).encode()
    bundle = OUT / "charybdis-dya-studio-ble-response-test.zip"
    with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(entries.items()):
            archive.writestr(name, data)
    with zipfile.ZipFile(bundle) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(entries)
        for name, sha in checksums.items():
            assert hashlib.sha256(archive.read(name)).hexdigest() == sha, name
    print(json.dumps({"result": "PASS", "source_files": len(sources), "zip_entries": len(entries),
                      "patch_replay": "identical to source", "right": str(OUT / right_name),
                      "right_sha256": verification["artifacts"]["charybdis_right.uf2"]["sha256"],
                      "bundle": str(bundle), "bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest()}, indent=2))


if __name__ == "__main__":
    main()
