# Contributing to Velvet Compendium

The project aims for accurate, edition-specific reference tools rather than universal formulas. Select a small, testable change and state what evidence supports it.

## Development conventions

- Keep each edition's data, rules, capabilities and source markers separate. An edition must remain unavailable until its own validated inputs are present. Do not alias missing games to another engine.
- Keep canonical identifiers stable. Localization should not silently invent official names or translate source claims without evidence. Add UI keys to EN/RU/JA/KO together and preserve placeholders.
- Prefer independent source controls, explicit uncertainty and small factual examples. Do not introduce proprietary game artwork, music, guide prose, raw captures, database dumps or bulk third-party data without redistribution rights.
- Before changing route mechanics, write failing tests and replay complete route certificates, not only local recipe examples. Preserve the differences between classic/progression, owned vs missing occurrences, current levels, declared conditions and actual ability to perform a route in game.
- Use synthetic accounts and private disposable fixtures. Keep session, credential, database, cache and build outputs outside version control.

See README for the current runnable commands. Dataset-dependent integration and browser tests need authorized local inputs; public smoke tests must not imply verification of unavailable game data. For UI changes, verify keyboard access, all four interface languages and small/big layouts.

## Pull requests

Include the reason for the change, scope, commands actually run, test evidence, expected limitations and relevant license/attribution information. Do not include private data or claim that a source-derived result is hardware-tested unless it was independently verified in the game.
