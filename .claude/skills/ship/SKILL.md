---
name: ship
description: Execute a board line end to end — pick it, do the work, land the trinity (code + docs + board line deleted), then spawn the egress reviewer on non-docs changes. Use to start or continue work on anything tracked in BOARD.md, and as the default way substantive changes land in this repo.
---

# /ship — execute one line

Arguments, if any, name the line. Otherwise take the **top** line of `BOARD.md`.

## 1. Claim

Read `BOARD.md`, `docs/index.md`, and `docs/principles.md`. Note any parallel agent's WIP or claimed line (see
`docs/principles.md#commits` for shared-tree rules) and announce the line you are taking.

If the line names a `board/<slug>.md`, read it: it holds the elaborated contract — scope, hazards, plan — and it is
where any working notes belong for the duration.

**Mid-task resume or compaction:** re-read the board line, its `board/<slug>.md` if any, and the touched `docs/` pages
before continuing.

## 2. Do the work

Read the `docs/` pages the line touches before editing code — and read `docs/hazards.md` before touching anything it
names (`hikari`/Discord, buttons/expiry, `krcg` loading/couplings, build/release/deploy). Fan out read-only subagents
freely on a cheap model for exploration.

**Scope grows in place.** When exploration reveals adjacent necessary work that shares the abstraction, do it inside this
task. Only genuinely separable discoveries go back through `/intake`. Never leave the board longer than you found it,
minus the line you completed.

Hold to `docs/principles.md` throughout (code, errors, testing budget & live-corpus rules, parallel-agent hygiene).
Pushing, `mise run release`, and any deploy are outward-facing: stop and ask the owner before each. Any post-deploy check
goes to `WATCH.md` rather than holding a `BOARD.md` line open.

## 3. Land the trinity

One unit of work is **one landing**, all three parts together:

1. **Code** changed and green — `mise run lint`, `mise run typecheck`, and `mise run test`. Every test added or modified traces to a
   `docs/` claim (curating redundant tests on a budget); unreached paths (`docs/principles.md#testing`) are verified the
   way that section says and noted in the report.
2. **`docs/`** — every page named in the line's doc-impact updated, or the absence justified in a sentence. Never keep a
   deprecated fact (git keeps history); keep `Status` in `docs/product.md` true, and record any newly discovered
   non-local trap in `docs/hazards.md`.
3. **Board** — delete the line (and its `board/<slug>.md`, unless another line still points at it). Completion is
   deletion.

Commit straight to `main` per `docs/principles.md#commits`, adding a `Friction: <short note>` trailer whenever the task
hit a second review round, an owner correction/pivot, a surprise, or an unexpected check failure.

## 4. Egress

**Docs-only changes skip `egress-reviewer`.** Otherwise, spawn `egress-reviewer` on the **strongest model**, giving it
only the commit range or diff and the deleted board line text — it reads `docs/` and the code itself with fresh context.

- **Every finding — blocking or advisory — is fixed in this change**, then re-run `egress-reviewer` on the whole range.
  If a finding is wrong, argue why in round 2 rather than skipping silently. Only a genuinely separable item goes through
  `/intake`.
- The cycle closes on **"Looks good."** After **two** rounds of disagreement, stop and escalate to the owner using the
  self-contained decision format in `docs/principles.md#talking-to-the-owner`. Do not go to three.

## 5. Report

Tell the owner: the line, what landed, which `docs/` pages moved, the commits (including any `Friction:` trailer), and
each review finding with what was done about it.

Bump `<!-- cycles-since-upkeep: N -->` at the bottom of `BOARD.md` by one. At 20, or a month after the last `/upkeep`,
run `/upkeep`.
