# Local game reference data (not included in this repository)

Velvet Compendium provides source code for 18 independently modeled game profiles: p1-ps1, p1-psp, p2-is, p2-ep, p3, p3-fes, p3p, p3r, p4, p4g, p5, p5r, p5s, smt3, smt4, smt4a, smt5, smt5v.
The public source release deliberately excludes all complete game datasets and upstream/raw or guide-derived reference data. A clean checkout is not a full game compendium. An edition becomes usable only after lawful local data has been supplied and explicitly imported. No data downloads or scraping happen automatically.

## Local data setup

Use only data you are legally authorized to obtain and use. Prepare a separate non-public directory with files named, as applicable:

- p1-ps1.json
- p1-psp.json
- p2-is.json
- p2-ep.json
- p3.json
- p3-fes.json
- p3p.json
- p3r.json
- p4.json
- p4g.json
- p5.json
- p5r.json
- p5s.json
- smt3.json
- smt4.json
- smt4a.json
- smt5.json
- smt5v.json

Each file must identify the exact matching edition and conform to the corresponding snapshot schema. checksums_accepted_snapshots.json records SHA-256, sizes and counts for the locally validated data version (hashes are not the datasets and do not provide download access). A user already possessing the matching authorized snapshots can place or mount those flat files locally; do not commit them, their archives, source guide captures, or a populated database. The importer accepts game-specific data, not a general substitute from another game.

From the backend directory, with the project environment and a disposable/test database configured for a first check, explicitly select the editions and authorized flat directory:

    python -m app.seed --snapshot-dir <authorized-flat-directory> --edition p5r

Use additional --edition arguments to seed only the specific supplied profiles. The data-free startup path is python -m app.seed --catalog-only. A read-only /datasets mount can be used when following the container run instructions. An accepted snapshot hash proves identity, not ownership or the player's game state. Test on a separate database before applying to a persistent database; never use another edition's snapshot.

## Offline source research and reproduction

The edition importers are source code for the previously validated normalization pipeline, not downloaders. They require both local raw inputs with the exact filenames/hashes in checksums*.json and some independent factual local reference files. Those inputs and references are intentionally not bundled. The importer --check only compares deterministic output with a local matching snapshot; it cannot work without all authorized input/reference files. No claim is made that every missing input can publicly be acquired or redistributed. Obtain any additional inputs directly from their rights holders or create your own lawful data after reviewing the schema and independent source evidence. New custom datasets are not accepted by the exact-fingerprint seed command simply because they match the structural schema: they require a separate authorized development/validation workflow and an independently reviewed new fingerprint. Do not bypass the existing hash gate. Do not circumvent access controls or automatically collect guide tables. The public source release supports source-only checks and synthetic fixtures without a game dataset; full source-specific integration tests require the local accepted data.

skill_inheritance_reference.json is a limited project-authored model/evidence document: arithmetic fixtures, conservative threshold policy, aggregate audit metadata and a few individually cited controls. It is not a full guide or downloadable game dataset. The code validates selected conditions, does not certify every route in the game, and excludes unsupported mechanics. See NOTICE.md for source attribution and scope. No official game art, audio recordings or full third-party guide copies are included.

Neither the presence of a public source URL nor a third-party software license guarantees permission for copying its entire database, another publisher's work, or game material. See NOTICE.md. If in doubt, keep game data local and consult the relevant rights holder.


Original [SMT IV](SMT4_NOTICE.md) and [Apocalypse](SMT4A_NOTICE.md) use distinct state-aware APIs. The two normalized private data files and raw normalization work are not included. Supply only authorized matching snapshots; exact reviewed SHA-256 checks remain mandatory.


Original [SMT V](SMT5_NOTICE.md) and [Vengeance](SMT5V_NOTICE.md) use distinct state-aware profiles including separate Essence and Miracle reference data. Supply only authorized matching data; the code repository contains none of the complete game datasets or raw source captures.
