#!/usr/bin/env python3
"""Install checksum-pinned public Sky130 HD timing corners inside the image."""

import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request

import zstandard


RELEASE = "sky130-ff08c23db8359afce3f134c454e7930586d0641c"
URL = (
    "https://github.com/fossi-foundation/ciel-releases/releases/download/"
    f"{RELEASE}/sky130_fd_sc_hd.tar.zst"
)
EXPECTED_SHA256 = "69500f75f639989fb2c01b5fa7347aa5972e80238abb4460a7304fa8de405977"
NAMES = {
    "sky130_fd_sc_hd__tt_025C_1v80.lib",
    "sky130_fd_sc_hd__ss_100C_1v60.lib",
    "sky130_fd_sc_hd__ff_n40C_1v95.lib",
}


def main():
    destination = Path("/opt/anchor-pdk/timing")
    destination.mkdir(parents=True, exist_ok=True)
    installed = {}
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / "sky130_fd_sc_hd.tar.zst"
        checksum = hashlib.sha256()
        with urllib.request.urlopen(URL, timeout=120) as source, archive.open("wb") as output:
            while chunk := source.read(1024 * 1024):
                checksum.update(chunk)
                output.write(chunk)
        if checksum.hexdigest() != EXPECTED_SHA256:
            raise RuntimeError("PDK release archive checksum mismatch")
        with archive.open("rb") as compressed:
            with zstandard.ZstdDecompressor().stream_reader(compressed) as stream:
                with tarfile.open(fileobj=stream, mode="r|") as tar:
                    for member in tar:
                        name = Path(member.name).name
                        if name not in NAMES or "sky130B" in Path(member.name).parts:
                            continue
                        # Copy file contents explicitly. Never extract paths,
                        # links, device nodes or permissions from the archive.
                        if not member.isfile() or name in installed:
                            raise RuntimeError(f"unexpected or duplicate library member: {member.name}")
                        with tar.extractfile(member) as source:
                            with (destination / name).open("wb") as output:
                                shutil.copyfileobj(source, output)
                        installed[name] = {
                            "archive_member": member.name,
                            "sha256": hashlib.sha256((destination / name).read_bytes()).hexdigest(),
                        }
        if installed.keys() != NAMES:
            raise RuntimeError(f"missing timing corners: {NAMES - installed.keys()}")
    (destination / "provenance.json").write_text(json.dumps({
        "release": RELEASE, "url": URL, "archive_sha256": EXPECTED_SHA256,
        "libraries": installed,
        "scope": (
            "Additional PVT analysis models. Compatibility with the routed "
            "platform and extraction assumptions must be verified separately."
        ),
    }, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
