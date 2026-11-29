# Corpus — upstream `krcg`

The card and rulings data, as the bot reads it from the `krcg` package (upstream `lionel-panhaleux/krcg`), locked at
**5.9**. Claims are from the krcg 5.9 source unless marked; re-check them against the locked version in `/upkeep`.
Non-local loading traps and private couplings live on [hazards.md](hazards.md#krcg-corpus-loading--couplings).

## Loading

- At start, `load_cards()` calls `krcg.load_online()` over an `aiohttp` session and keeps the whole corpus in memory.
  **A restart is the only refresh**, hence the daily scheduled restart ([operations.md](operations.md#deploy)). Never
  `krcg`'s plain `load()`: it reads a cached pickle first and would serve a stale corpus forever on an unattended host.
- `krcg.load_online()` silently falls back to `load()` (cached pickle in `TMPDIR`, then packaged VEKN CSVs) on error;
  production isolates `TMPDIR` and tests patch the local loaders to fail loud
  ([hazards.md](hazards.md#krcg-corpus-loading--couplings)).

## Shape the bot reads

- `CardDict`, keyed by id **and** by name. `CryptCard` / `LibraryCard`, told apart by `isinstance`; typed `Ruling`
  objects with `references` and `cards`; `variants` a list.
- Card text marks cards `<Name>` and italics `/like this/`. Ruling text marks cards `{id|Name}` — rendered by the id's
  `unique_name`, so advanced and group variants resolve exactly; the older bare `{Name}` still parses. Every embedded
  name equals its id's `unique_name` today, so rendering the embedded name would pass the suite too.
- Guild emoji names come from `search_dimensions["discipline"]` and their uppercase superior forms (some superior
  disciplines like `STR`/`MAL` appear only in library card text, not in `search_dimensions`), plus the bot's icon-name
  map (`EMOJI_NAME_MAP`).

## Card ids

Every id is **exactly 6 digits** today. The button trail depends on it ([buttons.md](buttons.md)): `load_cards` raises
at start on any id that does not fit, and a test sweeps the corpus in CI — both, because the test fires only on a push,
and a quiet month would let a live bot answer with the wrong cards first.

## Couplings the `<6` ceiling guards

The ceiling is deliberate: v5 was a rewrite, its cadence is hot (5.0→5.9 in 22 days), and `krcg` ships `py.typed`, so a
minor bump can break field access and the type check at once. **Bumping `krcg` is a code change, not a lockfile
refresh.** Private couplings guarded by `<6` are listed on [hazards.md](hazards.md#krcg-corpus-loading--couplings).
