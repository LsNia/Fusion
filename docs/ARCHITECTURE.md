# Architecture

Velvet Compendium is an edition-aware reference application. It separates catalogue data, engine capabilities, personal records and UI. The public source can run without game snapshots; availability depends on separately authorized and validated data.

## Components

| Component | Purpose |
| --- | --- |
| React / TypeScript / Vite | Responsive four-language interface; standard and mechanic-specific tools |
| FastAPI | Same-origin data and account API, strict request and response validation |
| SQLAlchemy / Alembic | Schema, transactional data import, owner-scoped records and migration history |
| Edition adapters | Deterministic documented mechanics; legacy card, Tarot, fixed recipes and ordinary fusion kept separate |
| Data importers | Edition identity, provenance, SHA verification and validation of facts; no automatic third-party data collection |

## Boundaries

- The edition registry describes capability, not availability. A dataset must have its exact marker, supported schema and appropriate rules before it becomes available. Failed multi-edition imports roll back as a unit.
- Queries operate on the selected edition. Skill/Persona labels, restrictions and source flags are not interchangeable between games.
- The standard route model uses occurrence-aware acyclic trees and independent witness validation. Strikers, Persona 1 and Persona 2 have dedicated contracts; unsupported operations are explicitly refused.
- Calculations read reference data and do not read a game save. Personal collection marks or declared current levels do not prove actual game state. Conditions and sourced acquisition labels remain advisory.
- Account preferences and personal records are kept separate from reference data. Language precedence is explicit account preference, explicit guest preference, supported browser language and English fallback; inference is not persisted. Source-accuracy warning opt-out is browser-local and requires explicit confirmation.

## Deployment boundary

The standard container and local development entry points are intended for loopback use. Keep database credentials, live volumes, session data and locally supplied snapshots out of Git; use a separate reviewed hosting configuration for any Internet-facing deployment. See README and SECURITY for the exact release scope and setup.
