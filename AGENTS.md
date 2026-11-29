# AGENTS.md

**krcg-bot** — a Discord bot showing V:tES cards: `/card <name>`, autocompleted, answers with the official text, image
and KRCG rulings, and buttons to navigate variants and cited cards. One Python module on raw `hikari` over the `krcg`
corpus, hosted once, on gravelines.

## Three lifespans

Every artifact has exactly one. Anything you cannot assign a lifespan to is noise: delete it.

- **Code** — permanent. Source of truth for *how*.
- **[`docs/`](docs/index.md)** — standing. Source of truth for *what is* and *what was decided*.
- **Task context** — ephemeral. Plans, findings, reasoning. Dies when the task completes. An in-flight board line may
  park its elaborated contract in `board/<slug>.md`; that file dies with the line.

Waiting items (on a date, person, external event, or live deploy) live in `WATCH.md` beside `BOARD.md`, created only
when needed.

## Start here

1. **[`docs/index.md`](docs/index.md)** — the map. Read [`docs/principles.md`](docs/principles.md) and any page your
   task touches *before* the code. Read [`docs/hazards.md`](docs/hazards.md) before touching anything it names.
2. **[`BOARD.md`](BOARD.md)** — actionable work now, in priority order. The goal is zero; completion is deletion.
   Continue an active line before opening a new one.

Context lives in `docs/`, asks live on `BOARD.md`. Never the other way round.

## The loops

- **`/intake`** — ingress. Challenge new work against `docs/` before it reaches `BOARD.md` (conflict, completability,
  scope, doc-impact); propose the line to the owner.
- **`/ship`** — take the top line, land code + updated `docs/` + deleted board line in one unit on `main`, then spawn
  `egress-reviewer` (docs-only changes skip `egress-reviewer`).
- **`/upkeep`** — every 20 shipped lines or monthly: docs/harness lint, board/watch eviction, and retrospective from
  transcripts and `Friction:` trailers.

Egress review is constructive (*"Looks good."* is normal) on a fresh context; all findings are fixed in the same change,
escalating to the owner after two rounds of disagreement.

## Models

Model choice is the owner's. Put the strongest model on intake, review, and decisions; use the cheapest model on
mechanical edits and read-only sweeps.

## Commands

`mise tasks` lists tasks: `mise run lint`, `mise run typecheck`, `mise run test`, `mise run serve`, `mise run release`. Dev token, CI, release,
and deploy procedures live in [`docs/operations.md`](docs/operations.md).

## Right now

Runs on gravelines, deployed from its latest GitHub release ([`pyproject.toml`](pyproject.toml) and git tags hold the
version; [`docs/product.md`](docs/product.md) holds the product scope).
