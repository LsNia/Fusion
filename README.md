<div align="center">

<img src="docs/assets/fusion-banner.svg" alt="Fusion - Velvet Compendium" width="100%">

# Velvet Compendium

**An edition-aware Persona and Shin Megami Tensei compendium and fusion planning toolkit.**

**Status: active development / non-final preview.** All 18 profiles are implemented in the reference model, but further testing and improvements are planned.

Search Personas and demons, compare skills and affinities, explore documented recipes, and build routes that respect the rules of the selected game — never a borrowed calculation from another edition.

`React 19` · `TypeScript` · `FastAPI` · `SQLAlchemy` · `PostgreSQL / SQLite`

[Features](#features) · [Edition support](#edition-support) · [Getting started](#getting-started) · [Quality & limitations](#quality--limitations)

**Interface languages:** English · Русский · 日本語 · 한국어

</div>
<details>
<summary>Кратко по-русски</summary>

**Статус: проект в активной разработке, это не финальная версия.**

Velvet Compendium — справочник и планировщик по разным изданиям Persona и Shin Megami Tensei. Каждое издание имеет собственные правила и отдельные данные. Интерфейс поддерживает русский, английский, японский и корейский языки.

В публичной версии репозитория содержится исходный код, а не содержимое игровых баз или личные данные. Поддерживаются все 18 профилей реестра: 13 изданий Persona, SMT III: Nocturne (общая основа Maniax/Chronicle), SMT IV, SMT IV: Apocalypse, SMT V и SMT V: Vengeance. Для расчётов необходима отдельная загрузка законно полученных и проверенных снимков соответствующего издания. Без игровых данных можно запустить локальный интерфейс и нажать «Попробовать синтетический пример»: это отдельный калькулятор и маршрут с вымышленными материалами, не игровое издание.

Скопируйте `.env.example` в локальный `.env`, задайте собственный пароль БД и запустите `docker compose up --build`. Откройте `http://localhost:5173/`. Не добавляйте `.env`, рабочую БД, игровые файлы или сохранения в Git. Рецепты основаны на источниках: всегда перепроверяйте сочетания и требования в игре.

</details>

> **Always check in the game.** Recipes and paths are calculated from edition-specific reference data, which may contain mistakes. The application cannot inspect your save, unlocks, actual inventory or hardware. A computed route is evidence within the documented model, not a guarantee of in-game success.

## Features

- **Edition-specific compendium:** searchable records, stats, affinity/resistance filters, skill learning tables, Japanese canonical names where verified, and provenance/conflict disclosure.
- **Modern fusion tools:** forward and reverse recipes, classic and strict-progression planning, acyclic occurrence-aware fusion trees, and supported skill-aware routes with concrete donors, training and transfers.
- **Separate older systems:** spell-card/Totem calculation for Persona 1, Tarot summoning reference and requirements for Persona 2, and fixed target-selected minimum-level recipes with a requirement cascade for Strikers.
- **A coherent visual language:** game-specific neutral artwork, Velvet theme, compact responsive layouts, and accessible localized controls. No official game media is required by the interface. Missing data are explicit and a clearly synthetic example is available in the no-data state.
- **Personal organization:** optional account, favorites, pinned records, collection marks and supported plans. Language follows explicit preferences before browser language; the first-visit source warning can be dismissed per browser origin.

## Edition support

The project registry contains 18 edition profiles. All 18 profiles have source-backed reference models: thirteen Persona profiles, SMT III Nocturne shared-core, original SMT IV, SMT IV: Apocalypse, original SMT V and SMT V: Vengeance. Availability depends on the appropriate edition snapshot being loaded; registry entries are not a promise of full data or feature coverage.

| Game | Documented record rows | Mechanic and scope |
| --- | ---: | --- |
| Persona (JP PS1) | 100 | Demon Spell Cards + named Totems; Japanese original, not altered NA Revelations |
| Persona (PSP) | 100 | Shared core with documented PSP overlay |
| Persona 2: Innocent Sin | 152 | Title-level Tarot reference; port-specific details not independently complete |
| Persona 2: Eternal Punishment | 163 | Title-level Tarot reference; card requirements and known/unknown conditions |
| Persona 3 (PS2) | 145 | Original edition fusion; randomized inheritance eligibility |
| Persona 3 FES | 169 | The Journey only, not The Answer |
| Persona 3 Portable | 173 | Own fixed and ordinary recipes; no inherited-skill randomness guarantee |
| Persona 3 Reload | 194 | Main campaign only; Episode Aigis excluded |
| Persona 4 (PS2) | 187 | Original rules, including randomized inheritance eligibility |
| Persona 4 Golden | 205 | Separate Golden rules and paginated recipe index |
| Persona 5 | 210 | Original, not Royal |
| Persona 5 Royal | 232 | Royal including documented DLC assumptions |
| Persona 5 Strikers | 67 | Explicit target-selected recipes and individual minimum material levels |
| SMT III: Nocturne | 183 | Maniax/Chronicle shared core: ordinary/conditional fusion, curse, Fiends, sacrifice, evolution, Mitama enhancement and bounded skill-aware routes |
| SMT IV | 426 | Original 3DS: state-aware race/Element and fixed fusions, explicit story/DLC/NG+ gates, manual inheritance, evolution and Whisper |
| SMT IV: Apocalypse | 413 | Separate 3DS/Final: state-aware race/Element and fixed fusions, skill potentials, inheritance, level-cap conditions, evolution and Whisper |
| SMT V | 229 | Original 2021 Switch: state-aware fusion, Elements, Miracles, Essence skills and affinities, Sutras, bounded skill routes |
| SMT V: Vengeance | 275 | Separate 2024 edition (patch 1.0.3): Canon of Creation/Vengeance, Godborn, Marici, innate and Magatsuhi reference, Essence and Sutra mechanics |

Across the reference profiles: **3,623 entity rows, 5,322 skill/reference labels, and 702 provenance records**. These are counts of the documented development datasets, not contents of a user's save or necessarily files shipped in this public distribution. P2 IS/EP are two title references, not four independently verified ports. Persona 1 uses separate source-backed core overlays; neither is an exhaustive port recreation.

**Registry coverage:** 18/18 independently modeled profiles. Availability still requires the matching authorized snapshot. No synthetic aliases or recycled rules.

## Getting started

> **Source-only distribution.** A clean checkout contains application code, reviewed source notes and checksum manifests, not the complete third-party game snapshots, upstream/raw guide sources, user databases or historical artifacts. The edition registry is visible, but games remain unavailable until you explicitly supply and validate matching authorized snapshots. No data are automatically downloaded. See [local reference data](backend/data/README.md).

### Clone

```sh
git clone https://github.com/LsNia/Fusion.git
cd Fusion
```

### Prerequisites

- Python 3.13 (the backend container targets this version; dependencies are pinned).
- Node.js 22 and npm; the frontend installs from `package-lock.json`.
- Docker Compose v2 for the containerized local stack, or local Python + Node for development.

### Local configuration

Configuration is local. Copy `.env.example` to `.env` and set your own strong database password before using the containerized stack. Do not copy someone else's `.env`, account data, database or session tokens. `.env` and database volumes belong outside version control. The example is not a production secret.

### Start a local containerized source-only workspace

Copy the sanitized example to your own local configuration (`cp .env.example .env`, or PowerShell `Copy-Item .env.example .env`), then set `POSTGRES_PASSWORD` to a unique long **alphanumeric** password (for example, generate one locally with `python -c "import secrets; print(secrets.token_hex(24))"`). Keep that value in your untracked `.env`, never in Git or a shared terminal transcript.

```sh
docker compose up --build
```

Open <http://localhost:5173/>. The database is on the internal container network and the backend is at <http://127.0.0.1:8000/api/health>. Only loopback host ports are mapped. The public Compose project is named `velvet-compendium-source` and uses its own `velvet_source_pg` volume. Do not override that identity to reuse another deployment or database volume. If host ports 5173 or 8000 are already occupied, use a separate reviewed local configuration or stop only your own source-only service; do not replace unrelated running services. Startup applies migrations and initializes the edition registry (`--catalog-only`) with no bulk game data. This is a local development stack, **not an Internet deployment**.

Stop it with `docker compose down`. The dedicated named database volume is retained; do not use `down -v` unless you deliberately want to erase the local database of this source-only workspace.

### Supply your own authorized matching data (optional)

If you own or otherwise are authorized to use the exact validated snapshots, keep a flat directory of those edition JSON files **outside the repository**. Set `FUSION_DATASET_DIR` in your local `.env` to that directory. The optional Compose overlay mounts it read-only and does not import it automatically:

```sh
docker compose -f compose.yaml -f compose.datasets.yaml up --build -d
docker compose -f compose.yaml -f compose.datasets.yaml exec backend python -m app.seed --snapshot-dir /datasets --edition p5r
docker compose -f compose.yaml -f compose.datasets.yaml restart backend
```

Choose only editions you actually supplied; repeat `--edition` for an atomic multi-edition import. After a successful import, restart the backend in this **local development stack** and refresh the browser: a running worker caches the published catalogue. The named database volume is retained. The manifest checks exact edition identity, size and SHA-256 before database writes; it does not confer redistribution rights or accept an arbitrary substitute. See [local data and source checks](backend/data/README.md). First validate data in a disposable local workspace. Never commit snapshots or a populated database.

### Run without Docker

Create a local `.venv` and install the pinned backend dependencies from the repository root:

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
```

Then use a **new local development database**, never your existing account database. In Bash:

```sh
cd backend
export APP_ENV=development
export DATABASE_URL=sqlite:///./velvet.dev.db
export COOKIE_SECURE=false
python -m alembic upgrade head
python -m app.seed --catalog-only
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In PowerShell, set the same variables with `$env:APP_ENV='development'`, `$env:DATABASE_URL='sqlite:///./velvet.dev.db'`, and `$env:COOKIE_SECURE='false'`. Run the frontend in a second terminal as shown below. The SQLite database is local, untracked and separate from any existing data.

### Frontend development

```sh
cd frontend
npm ci --ignore-scripts
npm run dev
```

The Vite development server uses port `5173` and proxies `/api` to a local backend at `http://127.0.0.1:8000` by default. `API_TARGET` is a local development override. A frontend build does not include your private database.

```sh
npm run build
```

### Explore the synthetic developer API

With no game data, you can still exercise a small, entirely invented example. It is not a game edition or an imitation of any game's data; it stays separate from the registry and never seeds the database.

- Open <http://127.0.0.1:8000/api/demo> for the synthetic catalogue.
- `POST /api/demo/fuse` accepts two distinct invented materials.
- `POST /api/demo/optimize` runs the shared planner on those synthetic values.

Example (Bash, local developer stack):

```sh
curl -H 'X-Velvet: 1' -H 'Content-Type: application/json' \
  -d '{"ingredients":["Copper Seed","Glass Reed"]}' \
  http://127.0.0.1:8000/api/demo/fuse
```

This returns a documented **synthetic** result, not a Persona from an actual game. The no-data UI shows the edition registry and availability status. Choose **Try synthetic demo** to try its separate pair calculator and target/owned/progression/classic route witness, using six invented items. The demo is separate from all real game editions; it does not save to accounts or collections. The API example is also available for developers.
### Tests

**Data-free public checks:** install the pinned Python dependencies into a fresh environment and run the explicitly selected tests from `backend/`:

```sh
python -m pytest -q -p no:cacheprovider tests/test_public_fixture.py tests/test_public_seed.py tests/test_public_security.py tests/test_migrations.py tests/test_edition_api_capabilities.py tests/test_p1_api_foundation.py tests/test_p2_api_foundation.py tests/test_strikers_api_foundation.py tests/test_refresh_throttle.py tests/test_accounts.py tests/test_session_precondition.py --deselect=tests/test_accounts.py::test_account_boundaries_and_new_device --deselect=tests/test_accounts.py::test_record_validation_and_named_builds --deselect=tests/test_session_precondition.py::test_stale_tab_cannot_access_or_mutate_other_account
```

These exercise synthetic fixtures, no-data registry/bootstrap behavior, security boundaries, migrations, typed API foundations and data-free account/session controls in disposable databases. The three explicitly deselected account tests require real authorized Royal snapshots; they are retained for full-data development, not skipped silently. A symlink-specific test can be skipped on operating systems/accounts that cannot create one. Build the frontend separately with `npm ci --ignore-scripts` and `npm run build` in `frontend/`.

**Clean source-only backend check:** 104 passed, one operating-system symlink-permission skip and three explicitly deselected real-data cases, with one existing TestClient deprecation warning. A separate local no-data HTTP smoke verified 25 cases including all 18 unavailable registry entries, the synthetic API, account isolation and request/security boundaries. The source-only check does not exercise release data, console hardware or hosting security. A clean dependency install with lifecycle scripts disabled and a production TypeScript/Vite build succeeded (2,169 modules; no obsolete raster assets copied). The isolated no-data runtime passed 25 independent HTTP assertions and 37 real Edge assertions across all four locales and 390/517/1440 widths, including the synthetic calculator and planning paths, account boundaries and no external network requests. Docker Compose configuration (base and read-only data mount) was validated, but Docker runtime and Linux execution were not tested in this gate. A separate development run with authorized local data passed 350 Python tests and 5,020 subtests, with one operating-system symlink skip and an existing deprecation warning. The separate explicit all-13 import passed 31 HTTP and seven representative real Edge assertions, including edition-specific tools and record isolation. Unsafe source URLs did not become clickable links. This is not a publicly reproducible no-data test claim, and the complete historic game-browser suite was not rerun in this publication gate.

**Non-final 18-profile publication check (2026-12-30):** a clean Linux source-only checkout passed all 105 selected data-free tests (three explicitly deselected real-data cases). All 18 authorized snapshots passed SHA-256 preflight, imported into a disposable SQLite database in one transaction, and returned matching entity, skill and source counts across all 18 catalogue APIs. The original IV/Apocalypse and V/Vengeance backend suite passed 73 tests; SMT III, IV/Apocalypse and V/Vengeance passed 33 headless Chromium journeys across all four locales. A separate tablet navigation regression checks all four locales at seven widths. A production TypeScript/Vite build succeeded. npm audit and OSV reported no known vulnerabilities in the checked locked dependencies at review time. The broader Linux backend regression passed 341 tests and 3,186 subtests. The 36 unsuccessful cases ended at missing independent reference/raw-source fixtures, rather than a mismatched runtime result. These fixtures are deliberately not included in the public repository or the normalized game-data archive. Across the complete browser regression and targeted rechecks, 246 distinct scenarios passed, including 12 visit-warning scenarios and four new tablet checks; six older browser reference comparisons require those local reference fixtures. This is a development checkpoint, not a production or in-game certification.

**Dataset-dependent development tests are retained as source, not claimed to pass on a source-only checkout.** Full reference conformance and game-browser journeys require separately authorized matching snapshots and, for some tests/importers, the corresponding local reference and raw files. Those are deliberately not distributed. Do not run bare `pytest` or full `npm run test` expecting real game controls to pass without these inputs. Playwright starts its own disposable loopback API and frontend; install Chromium with `npx playwright install chromium` or select an existing channel via `FUSION_TEST_BROWSER_CHANNEL=msedge`. Use `FUSION_TEST_PYTHON` if Python is not in the repository `.venv`. Default test ports are 18641/18642; opt-in readability `npm run test:wrap` uses configurable private 18651/18652. Never configure a test to use your real account database. Run heavy groups sequentially if resources are limited. Earlier full-data development results are not a clean public data-free test claim.

## How it works

```mermaid
flowchart LR
    Browser[React + TypeScript UI] -->|same-origin /api| API[FastAPI]
    API --> Profiles[Edition capabilities]
    Profiles --> Engine[Separate deterministic adapters]
    API --> Records[Account + personal records]
    Engine --> Data[Edition-scoped reference snapshots]
    Records --> DB[(SQLite / PostgreSQL)]
    Data --> DB
    Importers[Reviewed importers + source checks] --> Data
```

- `frontend/src/`: localized UI and separate mechanic-specific views.
- `backend/app/`: API, authentication, catalogue, version-specific engines and independent route-witness validation.
- `backend/alembic/`: versioned schema migrations.
- `backend/data/`: import/validation code, source provenance and edition-specific data handling. See [data documentation](backend/data/README.md).
- `backend/tests/` and `frontend/e2e/`: tests, with source/runtime scopes documented separately.

Read [Architecture](docs/ARCHITECTURE.md) and [Contributing](CONTRIBUTING.md) for development boundaries.

## Security & privacy

The public repository is a source distribution, not a deployment or an account backup. Application design includes hashed passwords, opaque session tokens stored as digests, guarded owner-scoped records, input validation, strict edition boundaries and loopback defaults for local development. Explicit interface preferences are distinct from language inference; visit opt-out is browser-local. There is no guarantee of absolute security. Use strong unique credentials and TLS/secure-cookie configuration before any network-accessible deployment. Keep your real database and credentials out of Git; never attach private data to a public issue.

See [SECURITY.md](SECURITY.md) for private vulnerability reporting and deployment boundaries. Development configuration is intentionally local; a hosted deployment needs a separate review of HTTPS, secure cookies, canonical allowed origins and trusted reverse proxy configuration.

## Quality & limitations

- Rules are modelled from separate reference data and independently checked examples. Some source disagreements remain visible in the provenance panel. A `Conflicting` source record is not a count of known incorrect recipes.
- Strict progression restricts missing ingredients by edition-specific level rules; classic may include higher-level materials. Neither mode guarantees actual access, stock, unlocks or a price in yen.
- Skill-aware routes use documented native donors and supported inheritance. Capacity is deliberately conservative where sources are ambiguous; randomized inheritance is not a promise. Skill cards, network/accident effects, actual learned save contents and some title-specific mechanics are outside scope.
- Strikers uses named material sets and per-material current-level minima. Multiple targets can share ingredients; the application does not infer a single result from an average level. Its acquisition and training paths are advisory, not a simulation of Persona Points or game state.
- Older Persona titles use separate card/summoning interfaces rather than inaccurate modern fusion trees.
- UI translations cover EN/RU/JA/KO. Unverified game names, skill text and source facts remain canonical English or source language rather than invented official translations.

See the source notes for edition-specific caveats. Source and integration tests do not replace direct verification on actual game hardware.

## Sources, rights & attribution

Velvet Compendium is an independent fan reference and is not affiliated with or endorsed by ATLUS or SEGA. Persona and Shin Megami Tensei are their respective owners' properties.

See [source attribution and rights](backend/data/NOTICE.md) for pinned upstream sources, exact Unlicense and Apache-2.0 notices, and edition-specific independent references. Those upstream licenses are not a blanket grant over underlying games, guide material or missing datasets. This distribution excludes bulk data, raw captures and proprietary game media. Barlow and Barlow Condensed use SIL Open Font License 1.1; exact notices are included in [frontend font licenses](frontend/public/licenses/). Dependencies retain their respective licenses. No project-wide code license is implied by public readability; consult any license explicitly supplied by the project owner.
### SMT III stateful integration

183 canonical demons, 252 native skills, 253 eligibility rules including Pierce, and 68 source records. Includes 12,181 ordinary pair recipes, 455 corroborated cursed race cells, nine Fiends, 24 evolution transitions and four Mitama enhancement profiles. The stateful tree tracks conditions independently per step; ordinary donor preparation can replay a selected conditional final fusion. Disputed cells and unverified outcomes remain explicit. See [SMT III source notice](backend/data/SMT3_NOTICE.md). The dataset is not included.


### SMT IV and SMT IV Apocalypse

Two independent original 3DS source models, 839 demon records and 574 skill labels. The state-aware engines require reported unlocks, protagonist level, Fusion Booster, DLC and NG+ conditions. State-free legacy Persona fusion endpoints are intentionally rejected. Forward/reverse and progression trees replay each fusion under the same state and bar cycles; skill planners use actual donor skills and explicit capacity. Evolution and Demon Whisper are separate event checks. Unknown or conflicting outcomes, random accidents and uncertain mutations are advisory rather than invented. See [SMT IV notice](backend/data/SMT4_NOTICE.md) and [Apocalypse notice](backend/data/SMT4A_NOTICE.md). Their game data remain separate and private.


### SMT V and SMT V: Vengeance

The original Switch game and patch-aware Vengeance are independently modeled, including 504 demon roster rows, 108 fixed recipes, 537 private Essence reference entries and separate Miracle state. Explicit unlock, DLC, NG+ and canon gates, Essence acquisition/consumption, skill transfer and affinity replacement, Sutra caps, and bounded replayable skill routes. Vengeance-only innate and Magatsuhi skills are reference labels, not ordinary transferable skills. Moral Transcendence levels up to 150 are tracked independently from Godborn; unsupported EXP/growth under level-changing Miracles and random events are advisory rather than fabricated. See [SMT V notice](backend/data/SMT5_NOTICE.md) and [Vengeance notice](backend/data/SMT5V_NOTICE.md). Game snapshots remain private. All 18 profiles are independent source-backed models, not hardware-certified or exhaustive combat simulators.


### Complete registry validation (2026-12-30)

Independent checksum and schema validation and a single atomic disposable SQLite import of all 18 authorized snapshots succeeded. All 18 profiles reported available, with 3,623 entity records, 5,322 skill/reference records, 702 source rows, 20,390 native learning links and 385 fixed recipe rows. The last two profiles passed 17 original-V and 11 Vengeance dedicated regression tests, 10 cross-edition HTTP tests, and 11 actual Edge browser scenarios across English, Russian, Japanese and Korean. The existing IV dual-profile 10-scenario Edge suite also passed after shared UI refactoring. The current source-only target suite passed 52 tests with 72 explicit data-required/OS skips; TypeScript/Vite production build succeeded. Full game hardware and real Internet deployment remain unverified.

The full private backend regression run passed 374 tests and 5,018 subtests, with one operating-system skip. Two historical test fixtures had assumed SMT V was unregistered; they were updated to preserve the same negative validation using an actually absent profile and both rechecks passed (376 unique passes across the full run and rechecks, not a single uninterrupted green run). No production data was modified.
