"""Public-source smoke tests: no game snapshots, raw tables or private files."""
from hashlib import sha256
import json
from pathlib import Path
import re
from types import MappingProxyType

import pytest
from app import catalog, snapshot_manifest
from app.demo import DEFAULT_TARGET
from app.main import app
from app.snapshot_manifest import SnapshotDigest, read_verified_snapshot
from fastapi.testclient import TestClient


HEADERS = {"X-Velvet": "1"}


def test_public_manifest_contains_only_sizes_and_hashes():
    expected = {"p5r", "p5", "p3r", "p4g", "p4", "p3", "p3-fes", "p3p",
                "p2-is", "p2-ep", "p1-ps1", "p1-psp", "p5s", "smt3", "smt4", "smt4a", "smt5", "smt5v"}
    assert set(snapshot_manifest.VERIFIED_SNAPSHOTS) == expected
    for digest in snapshot_manifest.VERIFIED_SNAPSHOTS.values():
        assert 0 < digest.size < 2_000_000  # exact read bound remains size + 1 for each profile
        assert re.fullmatch(r"[a-f0-9]{64}", digest.sha256)


def test_explicit_folder_gate_rejects_missing_foreign_or_unreviewed_bytes(tmp_path):
    with pytest.raises(ValueError, match="No reviewed normalized snapshot"):
        read_verified_snapshot("../p5r", tmp_path)
    with pytest.raises(ValueError, match="Could not read"):
        read_verified_snapshot("p5r", tmp_path)
    (tmp_path / "p5r.json").write_text('{"edition":"p5r","synthetic":true}', encoding="utf-8")
    with pytest.raises(ValueError, match="fingerprint"):
        read_verified_snapshot("p5r", tmp_path)
    # A user-supplied path pointing to a regular file is not a data folder.
    with pytest.raises(ValueError, match="not a directory"):
        read_verified_snapshot("p5r", tmp_path / "p5r.json")


def test_exact_bytes_are_decoded_once_with_a_synthetic_test_only_manifest(tmp_path, monkeypatch):
    # This unit test's invented file is never accepted as a real edition,
    # never seeded and never shipped as game data. The production mapping
    # remains immutable and contains only the fourteen reviewed hashes.
    edition = "unit-synthetic"
    raw = json.dumps({"edition": edition, "example": "not game data"}).encode("utf-8")
    spec = SnapshotDigest(len(raw), sha256(raw).hexdigest())
    monkeypatch.setattr(snapshot_manifest, "VERIFIED_SNAPSHOTS",
                        MappingProxyType({edition: spec}))
    data = tmp_path / f"{edition}.json"
    data.write_bytes(raw)
    assert read_verified_snapshot(edition, tmp_path) == {
        "edition": edition, "example": "not game data"}
    # Exact same apparent JSON meaning after a newline edit is a new digest.
    data.write_bytes(raw + b"\n")
    with pytest.raises(ValueError, match="fingerprint"):
        read_verified_snapshot(edition, tmp_path)
    wrong = raw.replace(b"not game data", b"new game data")
    assert len(wrong) == len(raw)
    data.write_bytes(wrong)
    with pytest.raises(ValueError, match="fingerprint"):
        read_verified_snapshot(edition, tmp_path)


def test_verified_bytes_still_require_valid_json_and_exact_edition_marker():
    # The helper is deliberately tested without any licensed input file.
    for raw, message in (
        (b"\x80", "Invalid verified"),
        (b"{", "Invalid verified"),
        (b"[]", "Expected"),
        (b'{"edition":"wrong"}', "Expected"),
    ):
        spec = SnapshotDigest(len(raw), sha256(raw).hexdigest())
        with pytest.raises(ValueError, match=message):
            snapshot_manifest._decode_snapshot(raw, "unit-synthetic", spec)


def test_directory_escape_via_symlink_is_rejected(tmp_path, monkeypatch):
    outside = tmp_path / "outside.json"
    raw = b'{"edition":"unit-synthetic"}'
    outside.write_bytes(raw)
    folder = tmp_path / "approved"
    folder.mkdir()
    try:
        (folder / "unit-synthetic.json").symlink_to(outside)
    except OSError:
        pytest.skip("This OS/account does not allow creating a symlink.")
    monkeypatch.setattr(snapshot_manifest, "VERIFIED_SNAPSHOTS",
                        MappingProxyType({"unit-synthetic": SnapshotDigest(len(raw), sha256(raw).hexdigest())}))
    with pytest.raises(ValueError, match="Invalid authorized snapshot file"):
        read_verified_snapshot("unit-synthetic", folder)


def test_demo_api_is_separate_from_real_registry_and_has_no_game_data():
    assert "demo" not in catalog.ENGINES
    with TestClient(app) as client:
        response = client.get("/api/demo")
        assert response.status_code == 200
        demo = response.json()
        assert demo["synthetic"] is True
        assert "not data from any game" in demo["description"]
        assert demo["default_target"] == DEFAULT_TARGET
        assert len(demo["entities"]) == 6 and len(demo["recipes"]) == 4
        assert {row["name"] for row in demo["entities"]} == {
            "Copper Seed", "Glass Reed", "Amber Twig", "Clock Bud", "Lumen Bloom", "Silver Thorn"}
        response = client.post("/api/demo/fuse", headers=HEADERS,
                               json={"ingredients": ["Glass Reed", "Copper Seed"]})
        assert response.status_code == 200
        assert response.json()["result"] == "Clock Bud"
        # Separate requests never mutate the fixture or an account/save.
        again = client.get("/api/demo")
        assert again.json() == demo
        assert client.post("/api/demo/fuse", json={"ingredients": ["Glass Reed", "Copper Seed"]}).status_code == 403
        assert client.post("/api/demo/fuse", headers=HEADERS,
                           json={"ingredients": ["Copper Seed", "Copper Seed"]}).status_code == 422
        assert client.post("/api/demo/fuse", headers=HEADERS,
                           json={"ingredients": ["Copper Seed", "unknown"]}).status_code == 422
        assert client.post("/api/demo/fuse", headers=HEADERS,
                           json={"ingredients": ["Copper Seed", "Silver Thorn"]}).status_code == 422


def test_demo_uses_actual_shared_optimizer_and_cycle_guards_through_public_api():
    with TestClient(app) as client:
        def plan(target=DEFAULT_TARGET, mode="progression", owned=()):
            return client.post("/api/demo/optimize", headers=HEADERS,
                               json={"target": target, "mode": mode, "owned": list(owned)})
        classic = plan(mode="classic")
        assert classic.status_code == 200
        classic = classic.json()
        assert classic["operations"] == 1
        assert set(classic["missing"]) == {"Glass Reed", "Silver Thorn"}
        strict = plan()
        assert strict.status_code == 200
        strict = strict.json()
        assert strict["operations"] == 2
        assert set(strict["missing"]) == {"Copper Seed", "Glass Reed", "Amber Twig"}
        assert [step["result"] for step in strict["steps"]] == ["Clock Bud", "Lumen Bloom"]
        # The higher-level owned species is a terminal exception, not an
        # invented lower-rank formula.
        owned = plan(owned=["Silver Thorn"])
        assert owned.status_code == 200
        assert owned.json()["operations"] == 1
        assert owned.json()["missing"] == ["Glass Reed"]
        # The single Glass Reed recipe is genuinely listed but would recur
        # through Lumen Bloom. It cannot become a complete unowned route.
        assert plan("Glass Reed", "classic").status_code == 422
        blocked = plan("Glass Reed", "progression")
        assert blocked.status_code == 422
        assert "lower-level" in blocked.json()["detail"]
        given = plan("Glass Reed", "progression", ["Lumen Bloom"])
        assert given.status_code == 200
        assert given.json()["operations"] == 1
        assert given.json()["missing"] == ["Copper Seed"]
        assert plan(owned=["Copper Seed", "Copper Seed"]).status_code == 422
        assert plan("unknown").status_code == 422


def test_real_fusion_algorithm_with_only_invented_source_rows():
    # A pure engine test, not a seeded snapshot or a game profile. All
    # identities, Arcana-like groups, skills and ranks below are invented.
    # The actual game registry and exact snapshot hashes are untouched.
    from app.fusion import RoyalFusion
    def entity(name, group, level, *, special=False, treasure=False):
        return {"name": name, "arcana": group, "level": level,
                "stats": [level] * 5, "skills": {}, "inherits": "fixture",
                "special": special, "treasure": treasure, "condition": ""}
    rows = [
        entity("Copper Seed", "Fixture Metal", 1),
        entity("Glass Reed", "Fixture Glass", 2),
        entity("Amber Twig", "Fixture Glass", 3),
        entity("Tiny Gear", "Fixture Clock", 1),
        entity("Small Wheel", "Fixture Clock", 3),
        entity("Clock Bud", "Fixture Clock", 5),
        entity("Lumen Bloom", "Fixture Clock", 8, special=True),
        entity("Silver Thorn", "Fixture Clock", 12),
        entity("Demo Gem", "Fixture Treasure", 1, treasure=True),
    ]
    ordinary_groups = ("Fixture Metal", "Fixture Glass", "Fixture Clock")
    rules = {
        "arcana": {
            group: {other: group if group == other else "Fixture Clock"
                    for other in ordinary_groups}
            for group in ordinary_groups
        },
        "treasure": {group: {"Demo Gem": 1} for group in ordinary_groups},
        "inheritance": {"fixture": ["fire"]},
    }
    skills = [{"name": "Fixture Spark", "element": "fire", "transferable": True, "unique": ""}]
    exact = [{"result": "Lumen Bloom", "ingredients": ["Copper Seed", "Amber Twig"]}]
    engine = RoyalFusion(rows, skills, exact, rules)
    # Different groups use the first eligible rank at/above the threshold.
    ordinary = engine.fuse(("Copper Seed", "Glass Reed"))
    assert ordinary.result == "Small Wheel" and ordinary.kind == "normal"
    assert ordinary in engine.recipes["Small Wheel"]
    # Same group uses descending eligible ranks, excluding the operands.
    assert engine.fuse(("Tiny Gear", "Clock Bud")).result == "Small Wheel"
    # Exact special precedence and a strict treasure step at current levels.
    assert engine.fuse(("Amber Twig", "Copper Seed")).result == "Lumen Bloom"
    assert engine.fuse(("Clock Bud", "Demo Gem"), level=5).result == "Silver Thorn"
    assert engine.fuse(("Clock Bud", "Demo Gem"), level=12) is None
    assert "Fixture Spark" in engine.allowed["Clock Bud"]
    assert engine.fuse(("Copper Seed", "Copper Seed")) is None
