# Watch

- **When:** After enabling `MESSAGE_CONTENT` privileged intent in the Discord Developer Portal for the dev and prod apps (before running `mise run release`).
- **Check:** Run `mise run serve` against a test guild, run `/forum enable <forum-channel>`, open a new thread naming cards in title/body (confirm card embeds post once with no buttons, a short grounded rulings answer citing Primogen rulings posts on rules questions, and a follow-up reply does not trigger), then `/forum disable <forum-channel>` (confirm new threads do not trigger).
- **Outcomes:** Pass → delete this file and proceed to `mise run release`. Fail → open a `BOARD.md` line for the fix.
