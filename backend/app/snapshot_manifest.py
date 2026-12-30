"""Byte-exact gate for an explicitly supplied, independently authorized local snapshot.

Only size/digest metadata is distributed here. This module does not contain,
download, scrape, locate or license any game dataset. A caller must supply
its own authorized directory and explicitly select an edition. A matching
digest establishes identity with the previously validated snapshot bytes,
not a redistribution license or permission to obtain the file elsewhere.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True, slots=True)
class SnapshotDigest:
    size: int
    sha256: str


# Fingerprints of the exact reviewed normalized bytes. Paths, proprietary
# contents and user/private data are deliberately absent.
VERIFIED_SNAPSHOTS: Mapping[str, SnapshotDigest] = MappingProxyType({
    "p5r": SnapshotDigest(379622, "b8987be2a4bef769bc68f12d9e8fd1e5df5f5735bafeb85d62ead25f9eab6982"),
    "p5": SnapshotDigest(341928, "f74068ada79d34e26ec5580a9d8a0e7e64c1a200d8d1b5aecce5785be8eab4a8"),
    "p3r": SnapshotDigest(303835, "4fb10ad4cd91d7242050b452541df84aa551f377e1ccf00eaace84f00ac1202f"),
    "p4g": SnapshotDigest(288628, "513ae232c42f62c367fff1ca3abcc00436071abbfbf78027a940fd153960736d"),
    "p4": SnapshotDigest(296979, "e1f52fe002b9306466ad26746c001a06e91dcfb7b3e31f3b20a9fee14fee5976"),
    "p3": SnapshotDigest(302971, "7a5fd2434de2dbc1f8669c8e11df321d00233a5ec06656d64f6402cfcb77bdfc"),
    "p3-fes": SnapshotDigest(247130, "25cfa3fdbec2497a3c68fdf165837a1d3e613d89cfeb695071cb415e9ae75ae9"),
    "p3p": SnapshotDigest(249667, "738bc115cbcfb84a0714254e0d592f9a3156bd41a2a3d8ceafa2bc3b4c9ab579"),
    "p2-is": SnapshotDigest(397120, "666559ed318aebe5a995decb6ef5c3b1fcf76fdffa61fb89e4a3bfc9280f438d"),
    "p2-ep": SnapshotDigest(412279, "47d14daa9caf6b172c9a15d729815ff9375ed0beb27cb287622240474e024d79"),
    "p1-ps1": SnapshotDigest(288740, "0b4815d4adad1f1bf8c271989f7569bc57a9f199728ffcf75f58f7c2854ccec2"),
    "p1-psp": SnapshotDigest(289371, "3fb122315b082a7e0210b9f28b468a6d673f7f92db37797781fbfde5fcabd875"),
    "p5s": SnapshotDigest(253630, "ad0224177cb400dbcf36a5c69b5022da9af1ca7623422f714849a81fc0d4d8fe"),
    "smt3": SnapshotDigest(406150, "6aebc1c87b7ff047bbbbe6a7b0d4e3b351a1aec36e1c770a09c3e39f90387999"),
    "smt4": SnapshotDigest(737389, "5f094650031fb6b2397aa8b2162d13486d3c405fd5e9336607e5d8bcd59b0d85"),
    "smt4a": SnapshotDigest(1071473, "ed825e39f4fa8b6e7a7aa5f4d79ece66943e176855997d092f08aae35bd3c17e"),
    "smt5": SnapshotDigest(522482, "c6f15242e1bd769cce49640d191b0d3f208c3fe9c87c75500759c5212b313140"),
    "smt5v": SnapshotDigest(1538183, "2da28d571979d6d014b2e24b89733668390726ca9f247ead3e6749fcf84cb54a"),
})


def _decode_snapshot(data: bytes, edition: str, expected: SnapshotDigest) -> dict:
    if len(data) != expected.size or sha256(data).hexdigest() != expected.sha256:
        raise ValueError(f"Snapshot bytes do not match the reviewed {edition} fingerprint.")
    try:
        # Parse exactly the bytes already checked (never re-open the file).
        result = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError(f"Invalid verified {edition} snapshot JSON.") from None
    if not isinstance(result, dict) or result.get("edition") != edition:
        raise ValueError(f"Expected {edition} snapshot edition.")
    return result


def read_verified_snapshot(edition: str, folder: Path) -> dict:
    """Read only <folder>/<edition>.json, checking the recorded exact bytes.

    Enforces an edition allowlist and rejects missing, nonregular or
    out-of-directory symlink targets. Even a changed/oversized file cannot
    cause an unbounded read. The caller must still validate the complete
    schema and construct the exact adapter before any SQL changes.
    """
    if not isinstance(edition, str) or edition not in VERIFIED_SNAPSHOTS:
        raise ValueError("No reviewed normalized snapshot for this edition.")
    expected = VERIFIED_SNAPSHOTS[edition]
    try:
        root = Path(folder).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Authorized snapshot folder is not a directory.")
        path = (root / f"{edition}.json").resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Invalid authorized snapshot file for {edition}.")
        with path.open("rb") as stream:
            raw = stream.read(expected.size + 1)
    except (OSError, RuntimeError):
        raise ValueError(f"Could not read the authorized {edition} snapshot from the supplied directory.") from None
    return _decode_snapshot(raw, edition, expected)
