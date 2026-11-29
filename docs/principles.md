# Principles

Paradigms chosen by the owner. `/intake` challenges an incoming ask against this page; `egress-reviewer` checks the
landed change against it. Overturning a principle is valid work; violating one silently is not. A dated line is a
decision Lionel took on that date.

## Code

**Tight, local, KISS.** No patterns, abstractions, or indirection for elegance's sake — they must earn their keep because
shallow layers add token cost and misuse surface for agentic workers.

**One module.** The whole bot is `src/krcg_bot/__init__.py`, plus a three-line `__main__.py`. Extract a module only
behind an interface much narrower than what it hides — layering ceremony (clean-arch, hexagonal) mass-produces shallow
modules.

**KISS means hazard-avoidance, not small diffs.** Big rewrites are cheap; what is expensive is non-local trap behaviour
invisible where it lives. Prefer the design a fresh agent understands from the files in front of it, and never defer a
rewrite because of diff size. Non-local traps across subsystems live in [hazards.md](hazards.md).

**Repetition over false abstraction.** Similar-looking but causally unrelated code stays repeated — factoring on
resemblance couples independent paths for no gain.

**One direction only.** `docs/` may name parts of the code; code and config files never point back at `docs/` or
`BOARD.md`, because docs move and rename without code edits.

**Comments are for local traps only, ≤2 lines.** Enforced by `edit-guard.py` (along with the ban on TODOs and multi-line
docstrings): `docs/` holds the why and the code shows the how.

**Raw hikari, no command framework.** A `hikari.GatewayBot` with `bot.listen()` listeners and two dispatch tables
(`COMMANDS_TO_REGISTER` by command name, `COMPONENTS` by the first 6 characters of `custom_id`) keeps dispatch explicit
with zero framework magic. `os.getenv` at point of use (no settings object); `__debug__` sets log level only; **card
facts come from `krcg`**, never hardcoded.

## Errors

**A refusal the reader can act on is a `CommandFailed(msg)`**, answered ephemerally with `msg`. Anything else logs its
traceback and answers "Command error". Handlers look cards up via `_card()` and parse trails via `_parse_stack()`, which
raise `CommandFailed`: a bare `CARDS[id]` or `int()` would show "Command error" on open pre-deploy buttons
([buttons.md](buttons.md#old-buttons-after-a-deploy-2026-07-29)). **Autocomplete never raises** — nothing can answer it
([hazards.md](hazards.md#hikari--discord-interactions)).

## State

**No database** (2026-07-27, narrowed 2026-11-29). Persistent state is limited to one atomic JSON file
(`KRCG_BOT_STATE`) holding opted-in forum channel IDs. Everything else reloads on start or lives in memory as state a
restart may lose: the corpus, guild emojis, expiry watchers, and the autocomplete cache.

## Testing

**Tests are on a budget, not a mirror of `docs/`.** Curate while implementing, at review, and at `/upkeep`: drop
scaffolding and redundant tests so the suite stays fast and high-signal. Test what the product does at its boundary —
never internals that calcify implementation.

- Every test traces to a claim in [product.md](product.md), [buttons.md](buttons.md), or a limit in
  [discord.md](discord.md); one that maps to no claim is evicted.
- **Tests run against the live corpus, always** (2026-07-26): no committed card fixture and no synthetic card built to
  reach an impossible branch, so tests catch real upstream corpus changes. Pick cards by shape (`find()`), never by
  name, and assert shape/limits rather than card text.
- **Mocks of our own code are banned.** Only three third-party stand-ins exist: `tests/conftest.py` fails loud on `krcg`
  local loaders ([hazards.md](hazards.md#krcg-corpus-loading--couplings)), `FakeInteraction` stands in for
  `AutocompleteInteraction` (signature pinned by a test), and `_local_http` serves local HTTP stand-ins for the Primogen
  MCP and OpenAI-compatible `/chat/completions` endpoints. The suite never reaches Discord.
- **What the suite does not cover** is verified another way or noted as unverified: expiry-watcher timing races are
  driven under a virtual clock outside the suite; `card`, `forum`, `on_message`, `switch_card`, and `make_public`
  handlers are verified via `mise run serve` against a test guild; `load_cards()`'s id-width guard ships untested
  because only a synthetic card hits it.
- **Weakening or deleting a test is an egress rejection** unless the `docs/`-declared behaviour changed (or `/upkeep`
  curates a redundant test).

`mise run lint`, `mise run typecheck`, and `mise run test` pass on every landing.

## Dependencies

Prefer what is already here, then a few lines, then a dependency; `uv.lock` moves only via `mise run update`. The
`hikari<3` and `krcg<6` ceilings are deliberate because bumping either past a minor is a code change
([hazards.md](hazards.md#hikari--discord-interactions), [hazards.md](hazards.md#krcg-corpus-loading--couplings)).

## Records

**No changelog.** Git history and GitHub generated release notes are the record *(2026-09-15: `CHANGELOG.md` stopped at
4.4 while 4.10 shipped)*.

**The README is for humans**, and outside `docs/` lint. It carries no badge restating `pyproject.toml` (those drift
silently) except the Python floor a contributor needs; the Test badge reads from Actions (2026-07-26). The Dark Pack
attribution in the README and on every card answer is not optional.

## Claims

**Tech claims: current docs first** (context7, the raw source), never recall. A failed fetch is not an absence — record
"unverified", never "undocumented" (2026-07-29). **Game-domain claims: the `primogen` MCP server
(`https://mcp.krcg.org/mcp`), never recall.**

## Commits

**Trunk-based**: small commits straight to `main`, no feature branches. Describe the change itself; `Fixes #N` above
trailers only for a real GitHub issue.

**Parallel agents on a shared tree:**
- Unrecognized changes in the working tree are another agent's WIP — never undo or clean them away.
- If an edit fails because a file moved, re-read before retrying.
- Re-read shared files (`BOARD.md`, `docs/`) right before writing, and stage/review only your own hunks.
- Run formatters or rewriters on your own files only.
- Fix failing checks whoever broke them.
- No git worktrees (they isolate edits and cost a merge) unless two active lines overlap heavily.

**Friction trailers:** record a `Friction: <short note>` trailer on commits whenever a task hit a second review round,
an owner correction or pivot, a surprise, or an unexpected check failure, so `/upkeep` can mine git history.

## Releases and deploys

**`mise run release` is the only way a version moves** (`major.minor`, default minor bump). **No release until CI is green
on the remote** (2026-07-26).

**One artifact per release, and nothing else is deployable** (2026-07-26). Both CI and `mise run deploy` converge the wheel
from the GitHub release so production always maps 1:1 to a tag and rollback is redeploying an older tag.

**Deploys live in this repo**, `ansible/`, never in a shared deploy repo (2026-07-26): the bot has no listener and no
database. CI deploys published releases; the laptop can converge the same wheel.

**No PyPI, no self-hosting** (2026-07-26): one hosted instance. The `krcg-bot` PyPI project is archived — **never yank
or delete it**, or a squatter could harvest `DISCORD_TOKEN` credentials from anyone trying to install it.

## Talking to the owner

**Delegated posture:** the agent ships, reviews, and commits each line to `main`. Interrupt the owner only for:
1. Intake acceptance (adding, dropping, or reordering `BOARD.md` lines).
2. A principle or paradigm choice.
3. Scope or phase changes.
4. Outward-facing or irreversible actions (push, release, deploy, answering GitHub issues).
5. An egress review deadlocked after two rounds.

**Self-contained decision format:** ask one decision per message, with numbered questions and short options
(recommendation first), all needed excerpts inline so the owner never has to open a file, and end the message before any
tool runs.
