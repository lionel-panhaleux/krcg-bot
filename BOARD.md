# Board

What must change. The goal is zero. **Completion is deletion** — no closed state, no archive; git history is the
record. Context lives in [`docs/`](docs/index.md), never here: a line that cannot be completed is documentation, and
belongs on a docs page instead.

`BOARD.md` holds only work actionable now (no waiting state). Anything waiting on a date, person, external event, or
live deploy goes to `WATCH.md` beside `BOARD.md` (created only when needed: when, what to check, what each outcome does).

**Order is priority**, and priority is decided by these rules, top down:

1. **Blocks someone else** — another person, another repo, another line.
2. **User-visible breakage.**
3. **User-visible feature.**
4. **Internal cleanup.**

Ties break to the smaller line.

---

- **Add public forum-thread review to `/upkeep`**: add a read-only `mise` task/script that queries recent active and public-archived threads (opening post, bot embeds/answer, reactions, and follow-up Judge/Rules Director replies) from a specified forum channel via Discord REST using the sops-decrypted bot token (without exposing the token), and add a forum-feedback review step to `.claude/skills/upkeep/SKILL.md` so `/upkeep` surfaces missed cards, prompt/wording friction, or Judge/Rules Director corrections for `/intake`. Done when the task dumps recent threads from the official VTES rulings forum cleanly, `mise run lint`, `mise run typecheck`, and `mise run test` pass, and `/upkeep` documents the review pass. Doc-impact: `docs/operations.md`.

<!-- cycles-since-upkeep: 6 -->
