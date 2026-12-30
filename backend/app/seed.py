"""Load selected edition snapshots. Run from backend: python -m app.seed."""
import argparse
import json
from pathlib import Path

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from .catalog_models import (Edition, Entity, Game, LearnedSkill, Rules,
                             Skill, Source, SpecialRecipe)
from .db import SessionLocal
from .edition_api import edition_api_capabilities
from .edition_metadata import (
    LEGACY_EDITION_IDS, has_edition_profile, validate_edition_content, validate_edition_metadata,
)

ROYAL_EDITION = "p5r"
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
ROYAL = DATA_DIR / f"{ROYAL_EDITION}.json"
# The entries without an adapter are deliberately discoverable but unavailable.
GAMES = {
    "p1": ("Persona", {"p1-ps1": "Persona (PS1)", "p1-psp": "Persona (PSP)"}),
    "p2-is": ("Persona 2: Innocent Sin", {"p2-is": "Persona 2: Innocent Sin"}),
    "p2-ep": ("Persona 2: Eternal Punishment", {"p2-ep": "Persona 2: Eternal Punishment"}),
    "p3": ("Persona 3", {"p3": "Persona 3", "p3-fes": "Persona 3 FES",
                         "p3p": "Persona 3 Portable", "p3r": "Persona 3 Reload"}),
    "p4": ("Persona 4", {"p4": "Persona 4", "p4g": "Persona 4 Golden"}),
    "p5": ("Persona 5", {"p5": "Persona 5", "p5r": "Persona 5 Royal"}),
    "p5s": ("Persona 5 Strikers", {"p5s": "Persona 5 Strikers"}),
    "smt3": ("SMT III", {"smt3": "Shin Megami Tensei III: Nocturne"}),
    "smt4": ("SMT IV", {"smt4": "Shin Megami Tensei IV"}),
    "smt4a": ("SMT IV: Apocalypse", {"smt4a": "Shin Megami Tensei IV: Apocalypse"}),
    "smt5": ("SMT V", {"smt5": "Shin Megami Tensei V", "smt5v": "Shin Megami Tensei V: Vengeance"}),
}


def check_snapshot(data: dict, edition: str = ROYAL_EDITION) -> None:
    # Reject an absent or foreign edition before any SQL statement.
    if not isinstance(data, dict) or data.get("edition") != edition:
        raise ValueError(f"Expected {edition} snapshot edition")
    if not has_edition_profile(edition):
        raise ValueError(f"No metadata profile for edition {edition}")
    for key in ("entities", "skills", "sources", "specials"):
        if not isinstance(data.get(key), list) or not all(isinstance(row, dict) for row in data[key]):
            raise ValueError(f"Expected a list of {key}")
    if not isinstance(data.get("rules"), dict):
        raise ValueError("Expected fusion rules")

    def unique(rows, key):
        values = [row.get(key) for row in rows]
        if not values or any(not isinstance(value, str) or not value for value in values):
            raise ValueError(f"Missing or duplicate {key}")
        if len(set(values)) != len(values):
            raise ValueError(f"Missing or duplicate {key}")
        return set(values)

    names = unique(data["entities"], "name")
    skills = unique(data["skills"], "name")
    sources = unique(data["sources"], "id")
    capabilities = edition_api_capabilities(edition)
    summoning = capabilities is not None and capabilities.mechanics == "tarot_summoning"
    spell_cards = capabilities is not None and capabilities.mechanics == "spell_card_fusion"
    strikers = capabilities is not None and capabilities.mechanics == "strikers_fusion"
    affinity_count = 10
    learned_min, learned_max = (1, 8) if summoning or spell_cards else (0, 120 if edition == "smt4a" else 99)
    max_base_level = 120 if edition == "smt4a" else 99
    affinity_codes = {"-", "wk", "rs", "nu", "rp", "ab"}
    if edition not in LEGACY_EDITION_IDS:
        metadata = validate_edition_metadata(
            edition, data["rules"].get("metadata"), entity_names=names, source_ids=sources,
        )
        affinity_count = len(metadata["affinity_elements"])
        affinity_codes = set(metadata["affinity_codes"])
    for source in data["sources"]:
        if (source.get("status") not in {"Verified", "Unverified", "Partial", "Conflicting"}
                or any(not isinstance(source.get(key), str)
                       for key in ("url", "imported", "notes", "conflicts"))):
            raise ValueError("Invalid source metadata")
    for row in [*data["entities"], *data["skills"], *data["specials"], data["rules"]]:
        if row.get("source_id") not in sources:
            raise ValueError("Missing source reference")
    for entry in data["entities"]:
        stats = entry.get("stats")
        elems = entry.get("elems")
        learned = entry.get("skills")
        level = entry.get("level")
        if (not isinstance(stats, list) or len(stats) != 5
                or not all(type(value) is int for value in stats)
                or not isinstance(elems, list) or len(elems) != affinity_count
                or any(not isinstance(code, str) or code not in affinity_codes for code in elems)
                or not isinstance(learned, dict) or not learned.keys() <= skills
                or not all(type(value) is int and learned_min <= value <= learned_max for value in learned.values())
                or type(level) is not int or not 1 <= level <= max_base_level):
            raise ValueError(f"Invalid data for {entry['name']}")
        condition_sources = entry.get("condition_source_ids", [])
        if (not isinstance(condition_sources, list)
                or any(not isinstance(ref, str) or ref not in sources for ref in condition_sources)):
            raise ValueError("Missing condition source reference")
        if "name_ja" in entry or "name_ja_source_id" in entry:
            if (not isinstance(entry.get("name_ja"), str) or not entry["name_ja"]
                    or entry.get("name_ja_source_id") not in sources):
                raise ValueError("Missing Japanese name source reference")
    if edition not in LEGACY_EDITION_IDS:
        validate_edition_content(edition, data, skills)
    if summoning:
        if data["specials"] or any(e["special"] is not False for e in data["entities"]):
            raise ValueError("Tarot summoning cannot include special fusion recipes")
    elif spell_cards:
        if data["specials"] or any(e["special"] is not False for e in data["entities"]):
            raise ValueError("Spell Card fusion cannot include Persona fusion recipes")
    elif strikers:
        if data["specials"] or any(e["special"] is not False for e in data["entities"]):
            raise ValueError("Strikers fixed recipes cannot include standard special fusion recipes")
    elif unique(data["specials"], "result") != {e["name"] for e in data["entities"] if e["special"]}:
        raise ValueError("Inconsistent special fusion flags")
    seen = set()
    for recipe in data["specials"]:
        items = frozenset(recipe["ingredients"])
        if (len(items) != len(recipe["ingredients"]) or not items <= names or items in seen
                or len(items) < 2 or recipe["result"] in items):
            raise ValueError("Invalid special ingredients")
        seen.add(items)


def _registered_adapter(edition: str):
    # Use the same exact-edition adapter registry as the API. A future game's
    # marker alone does not publish it, and no Royal fallback is allowed.
    from .catalog import ENGINES

    if edition not in ENGINES or not any(edition in versions for _, versions in GAMES.values()):
        raise ValueError(f"No registered adapter for edition {edition}")
    if not has_edition_profile(edition):
        raise ValueError(f"No metadata profile for edition {edition}")
    if edition_api_capabilities(edition) is None:
        raise ValueError(f"No API capability profile for edition {edition}")
    return ENGINES[edition]


def _validate_seed_data(data: dict, edition: str, adapter) -> None:
    check_snapshot(data, edition)
    # Construct the actual adapter before issuing SQL; reject incompatible rule
    # tables even when their snapshot marker and basic references are valid.
    rules = {key: value for key, value in data["rules"].items() if key != "source_id"}
    adapter(data["entities"], data["skills"], data["specials"], rules)


def ensure_catalog(db: Session) -> None:
    """Discover registered editions without reading datasets or publishing them."""
    for game_id, (title, _) in GAMES.items():
        if db.get(Game, game_id) is None:
            series = "Persona" if game_id.startswith("p") else "Shin Megami Tensei"
            db.add(Game(id=game_id, title=title, series=series))
    db.flush()
    for game_id, (_, versions) in GAMES.items():
        for key, title in versions.items():
            # Discover new releases without overwriting metadata or publishing flags
            # of existing independently maintained editions.
            if db.get(Edition, key) is None:
                db.add(Edition(id=key, game_id=game_id, title=title, engine=None))
    db.flush()


def _write_validated_data(db: Session, data: dict, edition: str) -> None:
    ensure_catalog(db)
    # Transaction belongs to the caller. Leave other editions and every user table untouched.
    version = edition
    for table in (LearnedSkill, SpecialRecipe, Rules, Skill, Entity, Source):
        db.execute(delete(table).where(table.version == version))
    db.execute(insert(Source), [dict(version=version, **row) for row in data["sources"]])
    for model, rows, columns in (
        (Skill, data["skills"], ("name", "source_id")),
        (Entity, data["entities"], ("name", "source_id", "arcana", "level")),
    ):
        db.execute(insert(model), [
            dict(version=version, **{key: row[key] for key in columns},
                 data={k: v for k, v in row.items() if k not in columns and k != "skills"})
            for row in rows
        ])
    db.execute(insert(LearnedSkill), [
        dict(version=version, entity=row["name"], skill=name, level=level)
        for row in data["entities"] for name, level in row["skills"].items()
    ])
    if data["specials"]:
        db.execute(insert(SpecialRecipe), [dict(version=version, **row) for row in data["specials"]])
    rules = data["rules"].copy()
    db.add(Rules(version=version, source_id=rules.pop("source_id"), data=rules))
    db.get(Edition, version).engine = version
    db.flush()


def seed(db: Session, path: Path | None = None, *, edition: str = ROYAL_EDITION) -> None:
    """Private/local seed workflow; preserve explicit path and Royal default."""
    adapter = _registered_adapter(edition)
    path = path if path is not None else DATA_DIR / f"{edition}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    _validate_seed_data(data, edition, adapter)
    _write_validated_data(db, data, edition)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--edition", action="append",
        help="exact game version; repeat for an atomic import of multiple editions (default: p5r)",
    )
    parser.add_argument("--path", type=Path, help="trusted local single-edition snapshot file (default: data/<edition>.json)")
    parser.add_argument("--catalog-only", action="store_true",
                        help="initialize edition registry only; never load or publish game data")
    parser.add_argument("--snapshot-dir", type=Path,
                        help="explicit authorized directory of byte-verified snapshots; requires --edition")
    args = parser.parse_args()
    if args.catalog_only:
        if args.edition is not None or args.path is not None or args.snapshot_dir is not None:
            parser.error("--catalog-only cannot be combined with data import options.")
        with SessionLocal.begin() as session:
            ensure_catalog(session)
        print("Edition catalog initialized.")
        return
    if args.snapshot_dir is not None and (args.path is not None or args.edition is None):
        parser.error("--snapshot-dir requires explicit --edition options and cannot be combined with --path.")
    editions = args.edition or [ROYAL_EDITION]
    if len(set(editions)) != len(editions):
        parser.error("Specify each edition only once.")
    if args.path is not None and len(editions) != 1:
        parser.error("--path requires exactly one edition.")
    # Check every requested registry key before opening the transaction.
    try:
        for edition in editions:
            _registered_adapter(edition)
    except ValueError as error:
        parser.error(str(error))

    if args.snapshot_dir is not None:
        from .snapshot_manifest import read_verified_snapshot

        # Public source-only import: validate the exact size/digest, complete
        # schema and adapter for EVERY requested edition before opening a SQL
        # transaction. Use those same decoded, verified bytes for the write.
        reviewed = {}
        try:
            for edition in editions:
                data = read_verified_snapshot(edition, args.snapshot_dir)
                _validate_seed_data(data, edition, _registered_adapter(edition))
                reviewed[edition] = data
        except ValueError as error:
            parser.error(str(error))
        with SessionLocal.begin() as session:
            for edition in editions:
                _write_validated_data(session, reviewed[edition], edition)
    else:
        # Legacy/private behavior: all selected snapshots commit together. A
        # failure in a later edition rolls back earlier imports/publication.
        with SessionLocal.begin() as session:
            for edition in editions:
                seed(session, args.path, edition=edition)
    for edition in editions:
        print(f"{edition} snapshot imported.")


if __name__ == "__main__":
    main()
