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

- Add short grounded rulings answers to opted-in /forum opening posts using 1 deterministic `vtes_rules_case` call to the primogen MCP (https://mcp.krcg.org/mcp) followed by 1 OpenAI-compatible `/chat/completions` call over aiohttp (defaulting to `gemini-3.5-flash-lite` with `reasoning_effort="medium"`, configurable via `LLM_BASE_URL`, `LLM_MODEL`, `LLM_REASONING_EFFORT`, `LLM_API_KEY`). Amend product.md scope from display-only and widen the /forum exception, skip posting an answer on `NO_RULES_QUESTION`, and degrade gracefully to card embeds alone on 429/503/timeout/unset key; done when mise run lint, typecheck, and test pass (covering embed limits, `NO_RULES_QUESTION` skip, and error/quota fallback) and mise run serve posts a short grounded answer citing primogen rulings on a new test-guild forum thread. Doc-impact: product.md, operations.md, hazards.md.

<!-- cycles-since-upkeep: 4 -->
