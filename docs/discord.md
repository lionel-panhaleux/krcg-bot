# Discord — the platform we run on

Standing knowledge of Discord and of `hikari`, scoped to what a card-display bot touches. Every claim names its source;
hikari claims are against the locked **2.5.0**. Re-check sources in `/upkeep`, not code. Non-local `hikari` / Discord
traps live on [hazards.md](hazards.md#hikari--discord-interactions).

## Reading the docs (2026-07-28)

Discord's docs live at `docs.discord.com/developers/*`; `discord.com/developers/docs/*` 301s **cross-host** to them.
Three ways a lookup lies: that redirect, pages past ~2500 lines that truncate, and a summarising fetch that drops
sentences from a page that arrived whole — indistinguishable from success. The page's own source is the `.mdx` in
`discord/discord-api-docs`, and it is greppable. A failed fetch is not an absence: a claim that could not be checked is
recorded **"unverified"**, never "undocumented".

## Interactions

- **An interaction must get its initial response within 3 seconds**; its token is valid for **15 minutes**, and edits
  through it only work inside that window.
  [receiving-and-responding](https://docs.discord.com/developers/interactions/receiving-and-responding) — why
  autocomplete is cached, and why a button watcher never waits past its token.
- **Ephemeral** responses (the `EPHEMERAL` flag) are visible only to the invoking user. [same page]
- **An autocomplete interaction has no initial response** — only its choices, so autocomplete must never raise
  ([hazards.md](hazards.md#hikari--discord-interactions)). [hikari 2.5, pinned by a test]
- **Gateway, not an HTTP interactions endpoint** (settled 2026-11-29). Discord documents local tunneling for HTTP
  interactions endpoints — `ngrok http` in
  [getting-started](https://docs.discord.com/developers/quick-start/getting-started) and `cloudflared tunnel` in
  [building-an-activity](https://docs.discord.com/developers/activities/building-an-activity) — so dev testability is
  not a blocker. We stay on the Gateway because an HTTP endpoint would add a public HTTPS listener (reverse proxy, TLS,
  DNS) on gravelines, require Ed25519 signature checks with Discord's routine automated verification
  ([interactions/overview](https://docs.discord.com/developers/interactions/overview#preparing-for-interactions)), and
  cannot receive guild events such as `THREAD_CREATE` / `MESSAGE_CREATE`
  ([webhook-events](https://docs.discord.com/developers/events/webhook-events)).

## Slash commands

- **A bulk overwrite replaces the whole set** (hikari `set_application_commands`). The bot overwrites only when the
  registered command names differ from its own.
  [application-commands](https://docs.discord.com/developers/interactions/application-commands#bulk-overwrite-global-application-commands)
- **Slash commands live on Discord, not on the host.** Stopping the process does not remove them.
  [server-setup `OPERATIONS.md`, "Retiring a service"]

## Components

- **≤5 action rows per message, ≤5 buttons per row, ≤80-character labels, ≤100-character `custom_id`**, unique within
  a message; a breach is a 400 on the whole interaction (enforced by the bot because `hikari` 2.5 does not check them —
  [hazards.md](hazards.md#hikari--discord-interactions)).
  [components/reference](https://docs.discord.com/developers/components/reference), 2026-07-28
- The row cap is the *legacy* message limit. The wider 40-component ceiling needs the `IS_COMPONENTS_V2` flag, under
  which `content` and `embeds` stop working — reaching for it means giving up the embed every answer is built on.
  [same page, 2026-07-28]
- **≤25 autocomplete choices.**
  [application-commands](https://docs.discord.com/developers/interactions/application-commands)

## Embeds

Title ≤256, description ≤4096, field name ≤256, field value ≤1024, ≤10 embeds and ≤6000 characters in total per message.
[message#embed-object-embed-limits](https://docs.discord.com/developers/resources/message#embed-object-embed-limits)

## Forums & Gateway intents

- **`MESSAGE_CONTENT` (`1 << 15`) is a privileged intent.** Without it enabled in the Developer Portal (and approved
  for verified / 100+ server apps), `message.content` arrives empty across Gateway and REST except for messages the bot
  sends, DMs, or messages that `@mention` the bot. Thread titles (`channel.name`) do not require it.
  [gateway#message-content-intent](https://docs.discord.com/developers/events/gateway#message-content-intent),
  [you-might-not-need-a-privileged-intent](https://docs.discord.com/developers/gateway/you-might-not-need-a-privileged-intent)
- **Forum opening posts share their ID with the thread.** Creating a thread in a `GUILD_FORUM` (type `15`) channel
  creates an opening message with `message.id == thread.id` and fires both `THREAD_CREATE` and `MESSAGE_CREATE`.
  Listening on `MESSAGE_CREATE` with `message_id == channel_id` runs once on new threads only and ignores replies.
  [topics/threads#forums](https://docs.discord.com/developers/topics/threads#forums),
  [resources/channel#start-thread-in-forum-or-media-channel](https://docs.discord.com/developers/resources/channel#start-thread-in-forum-or-media-channel)
