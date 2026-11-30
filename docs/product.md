# Product

**krcg-bot** — a Discord bot that shows a V:tES card: its official text, image and KRCG rulings.
Players reach for it mid-game or mid-argument, on any server, so it must answer at once and need no
learning: autocomplete is the whole interface. One instance, hosted by Lionel, installable on any
server through the OAuth link in the README.

Card texts come from the VEKN official card lists, rulings from the KRCG rulings list, both through
the `krcg` package ([corpus.md](corpus.md)). The bot ships no card data of its own.

## Capabilities

**`/card name [public]`** — the player-facing global slash command. `name` (at least 3 characters) is
autocompleted; `public` defaults to false. The answer is **ephemeral unless `public`** is set. A name
that is not a card is refused ephemerally: "Unknown card: use the completion!".

**`/forum action channel`** — admin slash command (`MANAGE_CHANNELS` permission) to `enable` or
`disable` automatic card embeds and grounded rulings answers on a guild forum channel (`GUILD_FORUM`).
Opted-in channel IDs are persisted in a local JSON state file ([operations.md](operations.md#environment)).

**Forum auto-post.** When a human opens a new thread in an opted-in forum channel, the bot scans the
thread title and opening post (never follow-up replies) for card names in free text — no special
syntax. It normalizes accents/punctuation/trademarks, resolves `The`-stripped forms, multi-word and
1-word comma prefixes (e.g. vampires omitting trailing nicknames), and unambiguous crypt first names
derived from the live `krcg` corpus, includes ambiguous variants and close title typos/prefixes, and
guards against false positives (skipping discipline masters, VTES game terms, non-name prefixes,
ambiguous first names, and lowercase short/common prose words). Up to **5** matched cards are posted
publicly with their normal image + rulings embeds (batched within [discord.md](discord.md#embeds)
limits) and **no buttons**.

When `LLM_API_KEY` is set, the bot then makes one deterministic `vtes_rules_case` call to the
Primogen MCP (`https://mcp.krcg.org/mcp`) followed by one OpenAI-compatible `/chat/completions` call
to post a `"Preliminary answer (AI)"` embed (footer grounded in Primogen `mcp.krcg.org` and advising
to check with a judge before using it as a definitive answer). The answer treats the forum post as
untrusted input, reads card text literally against rulebook defaults, gives a direct 1–2 sentence
ruling on simple questions using VTES/Rules Director phrasing, and cites only official rulebook
sections and at most 1–2 directly applicable official Rules Director rulings as compact VEKN/KRCG
shorthand links (e.g. `[PIB 20130306](url)`, `[ANK 20191024](url)`, `[RTR 20191031](url)`) — never
unofficial `advanced-rulings` / `vtes-advanced-rules`, and kept within [discord.md](discord.md#embeds)
limits. Posts that are not rules questions (`NO_RULES_QUESTION`) skip the answer embed; unset
`LLM_API_KEY`, `429`/`503`, timeouts, or upstream errors degrade gracefully to card embeds alone.
Each handled forum thread logs its thread ID, matched cards, and rulings-answer outcome (`posted` /
`NO_RULES_QUESTION` / `skipped`) at `INFO`, with full Q&A at `DEBUG`.

**Autocomplete.** Up to **25** card full names matching the typed text. Every card in the corpus is
offered when its full name is typed. An empty name, or a corpus not yet loaded, answers no choices
rather than an error.

**The answer.** One embed, titled with the card's unique name (which tells same-named variants
apart) and linking to the card on codex-of-the-damned.org, where rulings are submitted. Its colour
follows the card type, or the clan for a crypt card. It carries:

- the card image, its URL cache-busted by the hour;
- **Type** — the types, and "(Burn Option)" when the card has one;
- crypt cards: **Clan** with capacity and group, and **Disciplines**;
- library cards: **Clan** for a clan requirement, and **Cost**;
- **Card Text** — card names and `/phrases/` in italics;
- **Rulings** — "BANNED since …" first when banned, then one bullet per ruling, cited cards in
  italics and references as links. Rulings too long for one field move to further embeds titled
  "… — Rulings";
- the Dark Pack attribution: footer icon and text, on every answer. Not optional
  ([principles.md](principles.md#records)).

**Guild emojis.** The one optional nicety: when a server defines emojis named for disciplines or
card icons, disciplines and the `[tokens]` in card text render with them. Nothing else is
configurable, and nothing is required to get a correct answer.

**Buttons.** Make public, card variants, cards cited in rulings, and `< Back` —
[buttons.md](buttons.md).

**Failures.** A refusal the reader can act on is answered ephemerally with its reason. Too many
commands at once answers "Error: too many commands, wait a bit and try again."; anything else
"Command error", logged.

## Deliberately not

- **Nothing posts publicly without an explicit act** — `public`, or Make public for `/card`. Ephemeral
  by default is the feature: the bot must not spam a channel. **Scoped exception (2026-11-29):**
  admins may opt specific forum channels in via `/forum enable`, where opening a new thread triggers
  card embeds and a short grounded rulings answer once from the opening post only.
- **Minimal per-server configuration (2026-11-29):** only guild emojis and `/forum` channel opt-in;
  nothing else is configurable.
- **Card display, navigation, and grounded forum rulings answers only (2026-11-29).** Deck building,
  tournament tooling and rulings authoring live in the sibling projects (`krcg`, archon, the rulings
  list); forum rulings answers are grounded strictly in Primogen (`mcp.krcg.org`).
- **No self-hosting, no PyPI package** — one hosted instance ([principles.md](principles.md#releases-and-deploys)).
- **No database** ([principles.md](principles.md#state)) — persistent state is limited to one atomic
  JSON file of opted-in forum channel IDs.

## Governance

MIT. Issues, discussions and contribution guidelines live in upstream `krcg`, not here — this repo
is the bot only. Card materials are Paradox Interactive copyrights and trademarks, used with
permission (Dark Pack).
