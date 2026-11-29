---
name: intake
description: The ingress loop — challenge an incoming request, idea or discovery before it reaches BOARD.md or WATCH.md. Use whenever new work arrives (a user ask, a GitHub issue, something found mid-task) and it is not going to be done right now. Also use when tempted to write a TODO, a plan document or a follow-up ticket.
---

# /intake — guard coherence

No work reaches the board unchallenged. Ingress **proposes**; the owner accepts. Refusing a line is far cheaper than
evicting one later. This is judgement work: run it on the strongest model.

Read `docs/index.md`, `docs/hazards.md`, and `BOARD.md` (and `WATCH.md` if present) first. Then, for each incoming
item, answer four questions out loud, briefly:

## 1. Conflict

Does it contradict a decision in `docs/principles.md`, a scope line in `docs/product.md`, a standing decision in
`docs/buttons.md`, a Discord constraint in `docs/discord.md`, or a trap in `docs/hazards.md`? Does it duplicate a line
already on `BOARD.md` or `WATCH.md`?

- Contradicts a decision → **surface it as a decision to overturn**, not as a task. Changing a decision is valid work;
  silently violating one is not. Say which page and which line.
- Duplicates a line → say so and stop. Sharpen the existing line if the new information improves it.

## 2. Completability

Can you state a done-condition, machine-verifiable where possible ("`mise run test` green with a test over every card that …",
"`systemctl is-active krcg-bot`")?

- No done-condition → **it is not a line, it is documentation.** Put it on the right `docs/` page and say which. "Keep
  an eye on X" is always this.
- Waiting on a date, person, external event, or live deploy is not actionable now → goes to `WATCH.md` beside
  `BOARD.md` (created only when needed: when, what to check, what each outcome does), never `BOARD.md`.

## 3. Scope

Split **only on real abstraction boundaries**, so an agent can hold each part in context. Never split to defer, and
never split into a hierarchy — a hierarchy is a plan, and plans are pages.

If the item is small enough to do now and nothing is in flight, the right answer is often "do it now", not "add a
line".

## 4. Doc-impact

Name the `docs/` pages the work will change, or state "none" with a reason. `egress-reviewer` checks this. An item
whose doc-impact is "a new page" is usually a decision to make first.

## Then

Deliver a **self-contained proposal in chat** (numbered if multiple items): the ask, what the 4 challenges found, the
proposed position per the ranking rules at the top of `BOARD.md` (or `WATCH.md` if waiting), and the verbatim line —
then **end the message before writing** so the owner can accept, adjust, or reject without opening any file.

On acceptance, insert the verbatim line at that position: one line carrying the ask, its done-condition, and its
doc-impact (or create/update `WATCH.md`). Bulky context for an in-flight line goes in `board/<slug>.md` and is deleted
with the line; do not create one for a line you are not about to ship.
