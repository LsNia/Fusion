"""Source-bound skill policies are exact and fail closed for other editions."""
import json
from pathlib import Path

import pytest
from app.skill_route_profile import skill_route_profile
from app.build_routes import _capacity_limit, InvalidCertificate

REFERENCE = json.loads((Path(__file__).resolve().parents[1] / "data" / "skill_inheritance_reference.json").read_text(encoding="utf-8"))


def test_exact_known_skill_route_profiles():
    for edition in ("p5r", "p5", "p3r", "p4g", "p4", "p3", "p3-fes", "p3p"):
        policy = skill_route_profile(edition)
        assert policy.thresholds == tuple(tuple(pair) for pair in REFERENCE["editions"][edition]["thresholds"])
    original = skill_route_profile("p3")
    assert original.count_basis == "distinct_eligible_known"
    assert original.thresholds == ((0, 0), (1, 1), (6, 2), (9, 3), (12, 4), (24, 5), (32, 6))
    assert original.randomized and original.current_triples and not original.treasure_scalar
    assert original.ordinary_dyad_cap is None
    assert not skill_route_profile("p3r").randomized and not skill_route_profile("p3r").current_triples
    assert skill_route_profile("p3r").ordinary_dyad_cap == 4
    assert skill_route_profile("p4").excluded_donors == frozenset({"Izanagi-no-Okami"})
    assert not skill_route_profile("p4g").excluded_donors
    fes, portable = skill_route_profile("p3-fes"), skill_route_profile("p3p")
    assert fes.thresholds == ((0, 0), (1, 1), (6, 2), (9, 3), (12, 4), (24, 5), (32, 6))
    assert portable.thresholds == ((0, 0), (1, 1), (6, 2), (9, 3), (12, 4), (24, 5))
    for variant in (fes, portable):
        assert variant.randomized and variant.current_triples and not variant.treasure_scalar
        assert variant.count_basis == "distinct_eligible_known"
        assert variant.ordinary_dyad_cap is None
    for other in ("p3-answer", "smt5"):
        assert skill_route_profile(other) is None
        with pytest.raises(InvalidCertificate):
            _capacity_limit(other, set(), set(), [{"skill"}])


def test_capacity_is_edition_exact_even_with_same_inputs():
    child_skills = [{f"skill_{i}" for i in range(8)}, {f"skill_{i}" for i in range(8)}]
    eligible = {f"skill_{i}" for i in range(6)}
    initial = {"native"}
    # Duplicated held names count twice only in the independently verified P5/R
    # occupied-count model. PS2 P3 counts distinct eligible held names instead.
    assert _capacity_limit("p5r", initial, eligible, child_skills) == (4, "occupied_known", 16, 16, False)
    assert _capacity_limit("p3", initial, eligible, child_skills) == (2, "distinct_eligible_known", 6, 16, True)
    distinct = [{f"skill_{i}" for i in range(base, base+8)} for base in range(0, 32, 8)]
    all_eligible = set().union(*distinct)
    assert _capacity_limit("p3-fes", set(), all_eligible, distinct) == (6, "distinct_eligible_known", 32, 32, True)
    assert _capacity_limit("p3p", set(), all_eligible, distinct) == (5, "distinct_eligible_known", 32, 32, True)
