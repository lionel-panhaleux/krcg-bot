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

- **Tighten forum rulings formatting and embed title**: update `_RULES_SYSTEM_PROMPT` so simple questions get a direct 1–2 sentence answer (avoiding question-inversion and unnecessary filler) and official ruling links use compact VEKN/KRCG shorthand (`[PIB 20130306](url)`, `[ANK 20191024](url)`, `[RTR 20191031](url)`); rename the answer embed title from `"Rulings Answer"` to `"Preliminary answer (AI)"` with a clearer footer ("Grounded in Primogen (mcp.krcg.org) · Check with a judge before using this as a definitive answer"), and have `scripts/forum_threads.py` recognize both titles. Done when `mise run lint`, `mise run typecheck`, and `mise run test` pass with assertions covering the new title, footer, and prompt rules. Doc-impact: `docs/product.md`.

<!-- cycles-since-upkeep: 8 -->
