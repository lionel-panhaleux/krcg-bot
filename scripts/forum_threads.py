#!/usr/bin/env python3
"""Read-only Discord REST dumper for public forum threads during /upkeep review."""

from __future__ import annotations

import argparse
import asyncio
import datetime
import os
import pathlib
import subprocess
import sys
from collections.abc import Sequence

import hikari

DEFAULT_SECRETS = pathlib.Path("ansible/secrets/deploy.sops.yaml")
DEFAULT_LIMIT = 20
DEFAULT_MAX_MESSAGES = 50
AUTHORITY_USERS: dict[int, str] = {
    399325185892679691: "RD/IC",
    472153772328615959: "IC",
    161405930024468480: "IC",
}
TRUSTED_JUDGE_ROLE = "Judge"
ANSWER_EMBED_TITLES = frozenset({"Rulings Answer", "Preliminary answer (AI)"})


def _load_token(secrets_path: pathlib.Path) -> str:
    if env_token := os.getenv("DISCORD_TOKEN", "").strip():
        return env_token
    if not secrets_path.is_file():
        raise SystemExit(f"Secrets file not found: {secrets_path}")
    cmd = ["sops", "-d"]
    is_yaml = secrets_path.suffix in {".yaml", ".yml"}
    if is_yaml:
        cmd.extend(["--extract", '["discord_token"]'])
    cmd.append(str(secrets_path))
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        err = proc.stderr.strip() or f"sops exited with status {proc.returncode}"
        raise SystemExit(f"Failed to decrypt bot token via sops: {err}")
    if is_yaml:
        token = proc.stdout.strip()
        if not token:
            raise SystemExit(f"Empty discord_token in {secrets_path}")
        return token
    for line in proc.stdout.splitlines():
        stripped = line.strip()
        if stripped.startswith("DISCORD_TOKEN="):
            token = stripped.removeprefix("DISCORD_TOKEN=").strip().strip("\"'")
            if token:
                return token
    raise SystemExit(f"DISCORD_TOKEN not found in {secrets_path}")


def _format_ts(dt: datetime.datetime) -> str:
    return dt.astimezone(datetime.UTC).strftime("%Y-%m-%d %H:%M UTC")


def _format_reactions(reactions: Sequence[hikari.Reaction]) -> str:
    if not reactions:
        return ""
    parts = [f"{r.emoji} x{r.count}" for r in reactions]
    return "Reactions: " + ", ".join(parts)


def _summarize_bot_embeds(embeds: Sequence[hikari.Embed]) -> tuple[list[str], list[str], list[str]]:
    """Split bot embeds into (card_names, rulings_answers, other_embeds)."""
    cards: list[str] = []
    answers: list[str] = []
    others: list[str] = []
    for embed in embeds:
        title = (embed.title or "").strip()
        if title in ANSWER_EMBED_TITLES:
            answers.append((embed.description or "").strip())
        elif embed.url and "codex-of-the-damned.org" in embed.url:
            if title and title not in cards:
                cards.append(title)
        elif title.endswith(" — Rulings"):
            base = title.removesuffix(" — Rulings")
            if base and base not in cards:
                cards.append(base)
        else:
            body = (embed.description or "").strip()
            snippet = f"{title}: {body}" if title and body else (title or body)
            if snippet:
                others.append(snippet)
    return cards, answers, others


async def _list_forums(client: hikari.impl.RESTClientImpl) -> int:
    guilds = await client.fetch_my_guilds()
    found = 0
    for guild in guilds:
        try:
            channels = await client.fetch_guild_channels(guild.id)
        except hikari.ForbiddenError:
            continue
        for ch in channels:
            if isinstance(ch, hikari.GuildForumChannel):
                print(f"{ch.id}\t{guild.name} / #{ch.name}")
                found += 1
    if not found:
        print("No visible forum channels found.", file=sys.stderr)
    return 0


async def _fetch_member_roles(
    client: hikari.impl.RESTClientImpl,
    guild_id: hikari.Snowflake,
    user_id: hikari.Snowflake,
    role_names: dict[hikari.Snowflake, str],
    cache: dict[hikari.Snowflake, tuple[str, ...]],
) -> tuple[str, ...]:
    if user_id in cache:
        return cache[user_id]
    try:
        member = await client.fetch_member(guild_id, user_id)
    except (hikari.NotFoundError, hikari.ForbiddenError):
        cache[user_id] = ()
        return ()
    names = tuple(
        role_names[rid]
        for rid in member.role_ids
        if rid in role_names and role_names[rid] != "@everyone"
    )
    cache[user_id] = names
    return names


def _format_author(user: hikari.User, roles: Sequence[str]) -> str:
    name = user.global_name or user.username
    if authority := AUTHORITY_USERS.get(int(user.id)):
        return f"{name} [{authority}]"
    if TRUSTED_JUDGE_ROLE in roles:
        return f"{name} [{TRUSTED_JUDGE_ROLE}]"
    if not roles:
        return name
    return f"{name} ({', '.join(roles)})"


async def _dump_forum(
    client: hikari.impl.RESTClientImpl,
    channel_id: int,
    *,
    limit: int,
    days: int | None,
    max_messages: int,
) -> int:
    me = await client.fetch_my_user()
    channel = await client.fetch_channel(channel_id)
    if not isinstance(channel, hikari.GuildForumChannel):
        raise SystemExit(
            f"Channel {channel_id} is {type(channel).__name__}, expected a GuildForumChannel"
        )
    guild_id = channel.guild_id
    tag_names = {t.id: t.name for t in channel.available_tags}
    role_names = {r.id: r.name for r in await client.fetch_roles(guild_id)}

    cutoff = (
        datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days)
        if days is not None
        else None
    )

    threads_by_id: dict[hikari.Snowflake, hikari.GuildPublicThread] = {}
    for thread in await client.fetch_active_threads(guild_id):
        if thread.parent_id == channel.id and isinstance(thread, hikari.GuildPublicThread):
            threads_by_id[thread.id] = thread

    archived_cap = max(limit * 2, 50)
    archived_seen = 0
    async for thread in client.fetch_public_archived_threads(channel.id):
        if not isinstance(thread, hikari.GuildPublicThread):
            continue
        threads_by_id.setdefault(thread.id, thread)
        archived_seen += 1
        if cutoff is not None:
            if thread.archive_timestamp < cutoff:
                break
        elif archived_seen >= archived_cap:
            break

    threads = sorted(threads_by_id.values(), key=lambda t: int(t.id), reverse=True)
    if cutoff is not None:
        threads = [t for t in threads if t.created_at >= cutoff]
    threads = threads[:limit]

    active_count = sum(1 for t in threads if not t.is_archived)
    archived_count = len(threads) - active_count
    print(f"# Forum: #{channel.name} (`{channel.id}`)")
    print(
        f"Showing {len(threads)} thread(s) ({active_count} active, {archived_count} archived)"
        + (f", last {days} day(s)" if days is not None else "")
        + "."
    )

    role_cache: dict[hikari.Snowflake, tuple[str, ...]] = {}
    for thread in threads:
        messages = await client.fetch_messages(thread.id, after=0).limit(max_messages)
        state = "archived" if thread.is_archived else "active"
        tags = [tag_names[tid] for tid in thread.applied_tag_ids if tid in tag_names]
        tag_str = f" | tags: {', '.join(tags)}" if tags else ""
        print()
        print(f"## {thread.name}")
        print(
            f"- id: `{thread.id}` | created: {_format_ts(thread.created_at)}"
            f" | state: {state} | messages: {len(messages)}{tag_str}"
        )

        opening = next((m for m in messages if m.id == thread.id), None)
        if opening is not None:
            op_roles = await _fetch_member_roles(
                client, guild_id, opening.author.id, role_names, role_cache
            )
            print()
            print(f"### Opening post — {_format_author(opening.author, op_roles)}")
            if opening.content:
                print(opening.content.strip())
            if opening.attachments:
                files = ", ".join(a.filename for a in opening.attachments)
                print(f"[Attachments: {files}]")
            if rx := _format_reactions(opening.reactions):
                print(rx)
        else:
            print("\n### Opening post\n_(unavailable)_")

        bot_msgs = [m for m in messages if m.author.id == me.id and m.interaction_metadata is None]
        bot_msg_ids = {m.id for m in bot_msgs}
        print()
        print("### Bot response")
        if not bot_msgs:
            print("_(no bot response)_")
        else:
            all_cards: list[str] = []
            all_answers: list[str] = []
            all_others: list[str] = []
            bot_reactions: list[str] = []
            for msg in bot_msgs:
                cards, answers, others = _summarize_bot_embeds(msg.embeds)
                for c in cards:
                    if c not in all_cards:
                        all_cards.append(c)
                all_answers.extend(answers)
                all_others.extend(others)
                if msg.content and msg.content.strip():
                    all_others.append(msg.content.strip())
                if rx := _format_reactions(msg.reactions):
                    bot_reactions.append(rx)
            if all_cards:
                print(f"- Cards: {', '.join(all_cards)}")
            if all_answers:
                for ans in all_answers:
                    print("- Rulings Answer:")
                    print(ans)
            elif all_cards:
                print("- Rulings Answer: _(none)_")
            for other in all_others:
                print(f"- Other: {other}")
            for rx in bot_reactions:
                print(f"- {rx}")

        replies = [m for m in messages if m.id != thread.id and m.id not in bot_msg_ids]
        if replies:
            print()
            print("### Follow-up replies")
            for msg in replies:
                if msg.author.id == me.id:
                    cards, _, others = _summarize_bot_embeds(msg.embeds)
                    summary = f"Cards: {', '.join(cards)}" if cards else "; ".join(others)
                    print(f"- **Bot (/card)** ({_format_ts(msg.created_at)}): {summary}")
                    if rx := _format_reactions(msg.reactions):
                        print(f"  {rx}")
                    continue
                roles = await _fetch_member_roles(
                    client, guild_id, msg.author.id, role_names, role_cache
                )
                reply_hint = ""
                if msg.message_reference and msg.message_reference.id in bot_msg_ids:
                    reply_hint = " [replying to bot]"
                header = (
                    f"- **{_format_author(msg.author, roles)}** "
                    f"({_format_ts(msg.created_at)}){reply_hint}:"
                )
                body = (msg.content or "").strip()
                if not body and msg.attachments:
                    body = "[Attachments: " + ", ".join(a.filename for a in msg.attachments) + "]"
                print(header)
                if body:
                    print(f"  {body.replace(chr(10), chr(10) + '  ')}")
                if rx := _format_reactions(msg.reactions):
                    print(f"  {rx}")
        if len(messages) >= max_messages:
            print(f"\n_(truncated at {max_messages} messages)_")

    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only dump of recent public threads from a Discord forum channel."
    )
    parser.add_argument(
        "channel_id",
        nargs="?",
        type=int,
        help="Forum channel ID (omit to list visible forum channels)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"Maximum number of recent threads to dump (default: {DEFAULT_LIMIT})",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Only include threads created within the last N days",
    )
    parser.add_argument(
        "--max-messages",
        type=int,
        default=DEFAULT_MAX_MESSAGES,
        help=f"Maximum messages fetched per thread (default: {DEFAULT_MAX_MESSAGES})",
    )
    parser.add_argument(
        "--secrets",
        type=pathlib.Path,
        default=DEFAULT_SECRETS,
        help=f"Sops-encrypted secrets file (default: {DEFAULT_SECRETS})",
    )
    return parser


async def _run(args: argparse.Namespace) -> int:
    token = _load_token(args.secrets)
    rest = hikari.RESTApp()
    await rest.start()
    try:
        async with rest.acquire(token, hikari.TokenType.BOT) as client:
            if args.channel_id is None:
                return await _list_forums(client)
            return await _dump_forum(
                client,
                args.channel_id,
                limit=args.limit,
                days=args.days,
                max_messages=args.max_messages,
            )
    finally:
        await rest.close()


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.limit <= 0:
        raise SystemExit("--limit must be positive")
    if args.days is not None and args.days <= 0:
        raise SystemExit("--days must be positive")
    if args.max_messages <= 0:
        raise SystemExit("--max-messages must be positive")
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
