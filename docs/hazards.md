# Hazards — non-local traps

Non-local traps across subsystems. Read the section for any subsystem before touching it.

## hikari & Discord interactions

- **`GatewayBot.__init__` parses `DISCORD_TOKEN` at module import.** Importing `krcg_bot` fails without a well-formed
  token; [`tests/conftest.py`](../tests/conftest.py) assembles one with `".".join(...)` so secret scanners never trip on
  a token-shaped literal.
- **HTTP errors map on status alone (`ClientHTTPResponseError`),** never on Discord's JSON error code (401 →
  `UnauthorizedError`, 404 → `NotFoundError`). Discord's status/code for an expired interaction token is unverified
  (`50027` appears in the error table without pairing or status) — catch `ClientHTTPResponseError`, never a narrower
  subclass.
- **`AutocompleteInteraction` has no `create_initial_response`.** The error funnel in `on_interaction` cannot answer an
  autocomplete interaction, so autocomplete must never raise.
- **`hikari` 2.5 validates only that a row's components share a type.** Over-full rows (>5 rows, >5 buttons/row, >80-char
  label, >100-char `custom_id`) or duplicate `custom_id`s reach Discord and 400 the whole interaction; `_build_components`
  enforces every ceiling itself.
- **`MESSAGE_CONTENT` privileged intent must be enabled in the Discord Developer Portal** for both dev and prod apps;
  without it, connecting with `Intents.MESSAGE_CONTENT` fails with a disallowed-intents close code.
- **`hikari` 2.5 `GuildMessageCreateEvent.get_channel()` does not cache threads.** `on_message` fetches the thread via
  `bot.rest.fetch_channel(event.channel_id)` (gated behind `message_id == channel_id` so only opening posts hit REST).

## Button trails & expiry

Applies to `_switch_id`, `_parse_stack`, `_build_components`, `_expire_components`, and `make_public`.

- **Fixed-width packing with no separator (`switch-1<ids>`).** Card ids pack as 6-digit integers (`ID_WIDTH = 6`): an id
  outside `0..999999` silently desyncs every frame after it. Both `load_cards()` at startup and a CI test guard this.
- **Ping-pong duplicate `custom_id` at full depth.** `_build_components` caps the rendered stack at `MAX_FRAMES - 1`: at
  full depth, `< Back` and a ruling link spell the exact same `custom_id` on a ping-pong trail (`A→B→A→B`, 58
  mutually-citing pairs in the corpus), which 400s at Discord.
- **Versioned prefix checked before width/digits.** The 6-char dispatch prefix `switch` never changes so post-deploy
  open buttons still reach `switch_card` instead of hitting "Command error". Bumping the version char (`switch-1`),
  checked before width and digits, ensures old-format buttons raise `CommandFailed` rather than parsing as plausible
  wrong 6-digit ids.
- **`_expire_components` clock, claim, and races:**
  - Anchors `token_death` on its own start clock (`_now() + TOKEN_LIFETIME - TOKEN_MARGIN`), never message age —
    re-arming on an hours-old message holds a fresh 15-minute token.
  - Claims `EXPIRY[message.id]` before the first `await asyncio.sleep` (`if message.id in EXPIRY: return`) so a concurrent
    click loses cleanly without touching the winner's entry.
  - Returns without stripping when `EXPIRY > token_death` — the reader is still active, and the next click re-arms a
    watcher with a fresh token.
  - Re-loops if a click pushed `EXPIRY` past `honoured` while `edit_initial_response` was in flight, so newly rendered
    buttons still expire.
  - `make_public` leaves `EXPIRY` untouched so any parked watcher exits cleanly via `NotFoundError` instead of getting
    stranded.

## krcg corpus loading & couplings

- **`krcg.load_online()` swallows every exception.** It falls back silently to local `load()` (cached pickle in
  `TMPDIR`, then packaged VEKN CSVs), including on `PermissionError` when `/tmp` holds another UID's pickle — pinning a
  host to a stale corpus while systemd reports `active`. Production sets a private `TMPDIR=/opt/krcg-bot/cache` and
  `RuntimeMaxSec=1d` (daily restart is the only refresh); [`tests/conftest.py`](../tests/conftest.py) patches all four
  `load`/`load_local` bindings (`krcg` and `krcg.loader`) to raise so tests never pass against packaged data.
- **Private couplings guarded by `krcg<6`:** `krcg.models.Variant.Type.BASE` (`Variant` is not in `krcg.__all__`) and
  `CARDS.search_index.name.search_flat(name, 25)` (`CardDict.complete()` caps at 10, under Discord's 25).

## Forum rulings answers (Primogen MCP & LLM)

- **Streamable HTTP MCP headers & framing:** `https://mcp.krcg.org/mcp` expects
  `Accept: application/json, text/event-stream` on JSON-RPC POSTs and may respond with either `application/json` or
  `text/event-stream` (`data:` lines).
- **Card embeds post first; LLM/MCP failures never block them:** `on_message` posts matched card embeds before calling
  Primogen MCP and `/chat/completions`. Unset `LLM_API_KEY` short-circuits before MCP; `429`/`503`, timeouts, malformed
  payloads, and `NO_RULES_QUESTION` all return `None` without raising.
- **Primogen `vtes_rules_case` includes unofficial `the advanced rules` (`[advanced:...]`, `vtes-advanced-rules`):**
  prompting only against `advanced-rulings` still lets models cite `[advanced:...]`; `_RULES_SYSTEM_PROMPT` must ban
  those labels explicitly.

## Build, release & deploy

- **`uv pip install --reinstall` in `ansible/deploy.yml`:** `uv` skips a same-version wheel and still exits 0, which
  would report success without deploying the wheel.
- **`uv version --short --color never` in `mise.toml`:** prevents `FORCE_COLOR` from injecting ANSI codes into git tags.
- **Non-blocking stdio in Ansible:** Ansible refuses non-blocking stdio (such as an agent shell or `!` in Claude Code);
  run laptop deploys via `script -q /dev/null mise run deploy`.
- **GitHub Actions `production` environment buckets:** mixing up secrets (`DEPLOY_SSH_KEY`, used for both SSH and sops)
  and variables (`DEPLOY_HOST`, `DEPLOY_HOST_KEY`) fails silently.
- **`SOPS_AGE_SSH_PRIVATE_KEY_FILE` does not expand `~`:** passing `~/.ssh/id_deploy` in a GitHub Actions `env:` block
  fails to open the key; expand `$HOME/.ssh/id_deploy` in the `run:` shell instead.
- **`server-setup` deploy key is a sops recipient:** rotating `DEPLOY_SSH_KEY` in `server-setup` breaks CI secret
  decryption here until `.sops.yaml` names the new public key and `sops updatekeys` re-encrypts `ansible/secrets/*.sops.*`.
