---
name: upkeep
description: The maintenance loop — guard against rot across docs/, BOARD.md/WATCH.md, and the harness itself. Run every 20 shipped lines (the counter at the bottom of BOARD.md) or monthly, whichever comes first, and whenever docs feel out of step with the code.
---

# /upkeep — guard against rot

Four surfaces, in this order. Run lint sweeps, forum dumps, and transcript/git mining via scripts or cheap read-only
subagents so main context stays light; bring the strongest judgement to verdicts and proposals.

## 1. Docs & harness lint

Fan out cheap read-only readers over `docs/` (one page each plus the code it describes) and the harness files
(`AGENTS.md`, `CLAUDE.md`, `.agents/`, `.claude/`). Report:

- **Contradictions** between pages or between `docs/` and harness files.
- **Stale claims** — named functions, constants (`COMPONENTS_TIMEOUT`, `TOKEN_LIFETIME`, `TOKEN_MARGIN`, `MAX_FRAMES`,
  `ID_WIDTH`, `SWITCH_PREFIX`), dispatch tables, answer fields/messages, env vars, `mise.toml` tasks, workflow triggers,
  deploy paths, systemd unit settings, and back-pointers from code/config to `docs/`.
- **Domain claims vs external sources** — re-fetch the Discord references cited on `docs/discord.md` (raw `.mdx`, whole),
  verify the locked `hikari` and `krcg` versions still match `docs/discord.md`, `docs/corpus.md`, and `docs/hazards.md`,
  and re-read their source where cited. Flag dated decisions older than a year for owner re-confirmation.
- **Orphans** — a page unreachable from `docs/index.md`, or cited by nothing and untouched in 20 cycles (eviction
  candidate).
- **Page size & depth** — `docs/product.md` and `docs/principles.md` should defer trap depth to `docs/hazards.md` and
  topic depth to topic pages. A topic page earns existence only when the summary line pointing at it is much shorter
  than what it holds; otherwise fold it back. Also curate the test suite against `docs/principles.md#testing` (drop
  scaffolding and redundant tests).

Fix unambiguous lint issues in place; anything needing a decision goes through `/intake`.

## 2. Board & Watch eviction

Walk `BOARD.md` (and any recurring or stale items in `WATCH.md`, if present) **oldest-first** — `git blame BOARD.md`
knows line age. Every line gets a verdict, no line skipped twice running:

- **do** — still right and next; move it up.
- **watch** — waiting on a date, person, external event, or live deploy; move to `WATCH.md` (when, what to check, what
  each outcome does).
- **promote** — no done-condition; move the content to a `docs/` page and delete the line.
- **drop** — stopped mattering; delete it. **A drop owed to a GitHub issue reporter requires a reply, not silent
  deletion.**

The owner owns drops and reordering. Check `gh issue list --repo lionel-panhaleux/krcg-bot` (each open issue gets a
board line or a reply), and question the frame: are the ranking rules still true? Is the board trending shorter?

## 3. Forum-thread feedback

Run `mise run forum-threads 1239559343012319232 --days 30` (official VTES `#❓rules-questions`; omit the channel ID to
list visible forum channels, or pass `--limit N`) to dump recent active and public-archived threads via Discord REST
using the sops-decrypted bot token. Hand the dump to a cheap read-only helper if large, and inspect opening posts, bot
card embeds and rulings answers, reactions, and follow-up replies — weighting authority as `[RD/IC]` (Ankha, Rules
Director) > `[IC]` (Hugh, BCP CEO; Lionel/phoenix) > `[Judge]` (official linked `Judge` role only; ignore
`MANUAL-Judge` and `Archon-Judge`).

Guard against overtuning by triaging every signal into four buckets before calling `/intake`:

- **Aligned & actionable** → propose via `/intake` (missed/mis-matched cards, clear formatting/citation/UX friction,
  repeated prompt issues).
- **Single-thread reasoning miss** → hold back; do not overfit the prompt on one case. Wait for a recurring pattern
  across multiple threads (matching the "seen twice" rule below) before changing prompt, context, or model.
- **Misaligned or unaddressable** → drop (e.g. requests contradicting `docs/product.md` scope).
- **Already fixed on unreleased `main`** → ignore until after the next release.

Signals to look for when triaging:

- **Missed or mis-matched cards** — card names the bot failed to detect (e.g. partial vampire names, typos) or false
  positives it posted.
- **Prompt or wording friction** — answers that were unclear, overly verbose, off-tone, or drew negative reactions or
  user pushback.
- **Judge / Rules Director corrections** — threads where an IC or Judge corrected or superseded the bot's rulings
  answer, or cited an official ruling/rulebook section the bot missed.

## 4. Retrospective

Mine recent session transcripts and git `Friction:` trailers (`git log -n 40 --grep='^Friction:'` or recent commit
trailers) using cheap read-only helpers:

- **Question what is there first:** drop or update rules in `docs/principles.md` (or skills/charter) whose 1-line reason
  no longer holds.
- **Propose rules from repeated friction:** first encounter of a non-local trap → add directly to `docs/hazards.md`.
  Unaddressed friction seen **twice** → propose a concise rule (short constraint without aging examples + 1-line reason).
- **Turn failing rules into hooks:** a written rule that failed **twice** and can be checked by a script → turn it into a
  hook (e.g. in `.claude/hooks/edit-guard.py`) and delete the prose copy.
- **Sync with the pattern:** re-read the upstream gists:
  - `https://gist.github.com/lionel-panhaleux/3688f589baa4a0692e4ccfcc54827ed9`
  - `https://gist.github.com/lionel-panhaleux/9b979ce4801cf609e05290b5058ec817`
  - `https://gist.github.com/lionel-panhaleux/1dca66d29a8a86ca696b80dfac44c16d`
  Propose upstream changes that fit here and local improvements worth upstreaming.

Reset `<!-- cycles-since-upkeep: 0 -->` at the bottom of `BOARD.md`.
