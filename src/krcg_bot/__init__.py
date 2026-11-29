import asyncio
import datetime
import functools
import logging
import os
import re
import typing
import urllib.parse

import aiohttp
import hikari
import krcg
import krcg.models
from hikari.api import MessageActionRowBuilder
from hikari.impl.special_endpoints import AutocompleteChoiceBuilder

logger = logging.getLogger()
logging.basicConfig(format="[%(levelname)7s] %(message)s")

bot = hikari.GatewayBot(os.getenv("DISCORD_TOKEN") or "")

CARDS: krcg.CardDict = krcg.CardDict()

COMPONENTS_TIMEOUT = 300

# Watcher interaction token expires TOKEN_LIFETIME after start; never wait past it.
TOKEN_LIFETIME = 900
TOKEN_MARGIN = 30

# Discord component ceilings (breaching any 400s the interaction).
BUTTONS_PER_ROW = 5
MAX_ACTION_ROWS = 5
LABEL_MAX = 80
CUSTOM_ID_MAX = 100

# Fixed-width 6-digit ids with no separator; bump version char on encoding change.
ID_WIDTH = 6
SWITCH_PREFIX = "switch-1"
MAX_FRAMES = (CUSTOM_ID_MAX - len(SWITCH_PREFIX)) // ID_WIDTH

EMOJIS: dict[hikari.Snowflake, dict[str, hikari.Snowflake]] = {}
EMOJI_NAME_MAP: dict[str, str] = {
    "action": "ACTION",
    "modifier": "ACTION MODIFIER",
    "reaction": "REACTION",
    "combat": "COMBAT",
    "political": "POLITICAL ACTION",
    "ally": "ALLY",
    "retainer": "RETAINER",
    "equipment": "EQUIPMENT",
    "merged": "MERGED",
    "flight": "FLIGHT",
    "conviction": "1 CONVICTION",
}
NAME_EMOJI_MAP = {v: k for k, v in EMOJI_NAME_MAP.items()}
# message id -> idle deadline; entry exists iff a watcher is parked on it.
EXPIRY: dict[hikari.Snowflake, float] = {}


class CommandFailed(Exception):
    """User-actionable failure; message is sent ephemerally."""


@bot.listen()
async def on_ready(event: hikari.StartedEvent) -> None:
    me = bot.get_me()
    if me is not None:
        logger.info("Logged in as %s", me.username)
    application = await bot.rest.fetch_application()
    commands = [
        bot.rest.slash_command_builder("card", "Display card and rulings")
        .add_option(
            hikari.CommandOption(
                type=hikari.OptionType.STRING,
                name="name",
                description="The card name",
                is_required=True,
                min_length=3,
                autocomplete=True,
            )
        )
        .add_option(
            hikari.CommandOption(
                type=hikari.OptionType.BOOLEAN,
                name="public",
                description="Display publicly",
                is_required=False,
            )
        )
    ]
    try:
        registered_commands = await bot.rest.fetch_application_commands(
            application=application,
        )
        if {c.name for c in commands} ^ {c.name for c in registered_commands}:
            logger.info("Updating commands: %s", commands)
            registered_commands = await bot.rest.set_application_commands(
                application=application,
                commands=commands,
            )
    except hikari.ForbiddenError:
        logger.exception("Bot does not have commands permission")
        return
    except hikari.BadRequestError:
        logger.exception("Bot did not manage to update commands")
        return
    for command in registered_commands:
        try:
            COMMANDS[command.id] = COMMANDS_TO_REGISTER[command.name]
        except KeyError:
            logger.exception("Received unknow command %s", command)


@bot.listen()
async def on_connected(event: hikari.GuildAvailableEvent) -> None:
    me = bot.get_me()
    if me is not None:
        logger.info("Logged in %s as %s", event.guild.name, me.username)
    emojis = await bot.rest.fetch_guild_emojis(event.guild.id)
    # emojis named for the convention (flight) or for the card text token (FLIGHT)
    valid_names = (
        set(CARDS.search_dimensions["discipline"]) | set(EMOJI_NAME_MAP) | set(NAME_EMOJI_MAP)
    )
    valid_emojis = [emoji for emoji in emojis if emoji.name in valid_names]
    EMOJIS[event.guild.id] = {
        EMOJI_NAME_MAP.get(emoji.name, emoji.name): emoji.id for emoji in valid_emojis
    }
    logger.info("Emojis %s", EMOJIS)


async def _interaction_response(interaction: hikari.PartialInteraction, content: str) -> None:
    try:
        if isinstance(interaction, hikari.interactions.base_interactions.MessageResponseMixin):
            await interaction.create_initial_response(
                hikari.interactions.base_interactions.ResponseType.MESSAGE_CREATE,
                content,
                flags=hikari.MessageFlag.EPHEMERAL,
                embeds=[],
                components=[],
            )
        else:
            raise TypeError("Incompatible interaction")
    # Acked or non-message interactions fall back to webhook.
    except (hikari.BadRequestError, TypeError):
        await bot.rest.execute_webhook(interaction.application_id, interaction.token, content)


@bot.listen()
async def on_interaction(event: hikari.InteractionCreateEvent) -> None:
    if not event.interaction:
        return
    logger.info(
        "Interaction %s from %s (Guild %s - Channel %s). Args: %s",
        getattr(
            event.interaction,
            "command_name",
            getattr(event.interaction, "custom_id", "?"),
        ),
        event.interaction.user.username,
        event.interaction.guild_id,
        event.interaction.channel_id,
        {
            option.name: option.value
            for option in (getattr(event.interaction, "options", None) or [])
        },
    )
    try:
        if isinstance(event.interaction, hikari.CommandInteraction):
            assert event.interaction.type == hikari.InteractionType.APPLICATION_COMMAND
            command = COMMANDS[event.interaction.command_id]
            await command(
                event.interaction,
                **{option.name: option.value for option in event.interaction.options or []},
            )
        elif isinstance(event.interaction, hikari.AutocompleteInteraction):
            assert event.interaction.type == hikari.InteractionType.AUTOCOMPLETE
            options = {option.name: option.value for option in event.interaction.options or []}
            name = options.get("name")
            if isinstance(name, str):
                await autocomplete_name(event.interaction, name)
            else:
                await autocomplete_name(event.interaction, None)
        elif isinstance(event.interaction, hikari.ComponentInteraction):
            assert event.interaction.type == hikari.InteractionType.MESSAGE_COMPONENT
            component = COMPONENTS[event.interaction.custom_id[:6]]
            await component(event.interaction)
    except CommandFailed as exc:
        logger.info("Command failed: %s - %s", event.interaction, exc.args)
        if exc.args:
            await _interaction_response(event.interaction, exc.args[0])
    except TimeoutError:
        logger.info("Command failed: Timeout")
        await _interaction_response(
            event.interaction,
            "Error: too many commands, wait a bit and try again.",
        )
    except Exception:
        logger.exception("Command failed: %s", event.interaction)
        await _interaction_response(event.interaction, "Command error")


async def load_cards() -> None:
    global CARDS
    async with aiohttp.ClientSession() as session:
        CARDS = await krcg.load_online(session)
    # Ids outside 0..999999 silently desync fixed-width button trails.
    for card_data in CARDS.cards():
        if not 0 <= card_data.id < 10**ID_WIDTH:
            raise RuntimeError(
                f"Card id {card_data.id} does not fit {ID_WIDTH} digits: buttons cannot spell it"
            )
    logger.info("Loaded %s cards", len(CARDS))


def main() -> None:
    logger.setLevel(logging.DEBUG if __debug__ else logging.INFO)
    asyncio.run(load_cards())
    bot.run()
    # Reset log level so tests are not affected.
    logger.setLevel(logging.NOTSET)


async def card(
    interaction: hikari.CommandInteraction,
    name: str,
    public: bool = False,
) -> None:
    if name not in CARDS:
        raise CommandFailed("Unknown card: use the completion!")
    flags = hikari.MessageFlag.EPHEMERAL if not public else hikari.MessageFlag.NONE
    card_data = CARDS[name]
    embeds = _build_embeds(interaction.guild_id, card_data)
    components = _build_components(card_data, public)
    await interaction.create_initial_response(
        hikari.ResponseType.MESSAGE_CREATE,
        embeds=embeds,
        components=components,
        flags=flags,
    )
    await _expire_components(interaction)


def _now() -> float:
    return asyncio.get_running_loop().time()


def _idle_until() -> float:
    return _now() + COMPONENTS_TIMEOUT


async def _expire_components(
    interaction: hikari.CommandInteraction | hikari.ComponentInteraction,
    message: hikari.Message | None = None,
) -> None:
    """Strip buttons after COMPONENTS_TIMEOUT idle; awaits until stripped or released."""
    if message is None:
        try:
            message = await interaction.fetch_initial_response()
        # Dismissed or expired before we learned message.id.
        except hikari.ClientHTTPResponseError:
            return
    if message.id in EXPIRY:
        return
    # Anchor token_death to watcher start, not message age (re-arming mints a fresh token).
    token_death = _now() + TOKEN_LIFETIME - TOKEN_MARGIN
    # Claim before first sleep so concurrent clicks know a watcher is parked.
    EXPIRY[message.id] = _idle_until()
    try:
        while True:
            while (left := min(EXPIRY.get(message.id, 0), token_death) - _now()) > 0:
                await asyncio.sleep(left)
            # Token expired before reader did; leave buttons so next click re-arms.
            if EXPIRY.get(message.id, 0) > token_death:
                return
            honoured = EXPIRY.get(message.id, 0)
            await interaction.edit_initial_response(components=[])
            # Re-loop if a click pushed EXPIRY while edit_initial_response was in flight.
            if EXPIRY.get(message.id, 0) <= honoured:
                break
    # Dismissed or deleted by make_public.
    except hikari.NotFoundError:
        pass
    # Catch superclass (expired-token status/code unverified); next click re-arms.
    except hikari.ClientHTTPResponseError:
        logger.warning("left components in place on interaction %s", interaction.id)
    finally:
        EXPIRY.pop(message.id, None)


@functools.lru_cache(4096)
def _autocomplete_cache(name: str) -> list[str]:
    # not CARDS.complete(): it caps at 10 candidates, discord takes 25
    cards = CARDS.search_index.name.search_flat(name, 25)
    candidates = [card.full_name for card in cards]
    if not candidates and name in CARDS:
        candidates = [CARDS[name].full_name]
    return candidates


async def autocomplete_name(
    interaction: hikari.AutocompleteInteraction, name: str | None = None
) -> None:
    # AutocompleteInteraction cannot use the error funnel; never raise here.
    if not name or not CARDS:
        await interaction.create_response([])
        return
    candidates = _autocomplete_cache(name)
    await interaction.create_response(
        [AutocompleteChoiceBuilder(name=n, value=n) for n in candidates]
    )


async def switch_card(interaction: hikari.ComponentInteraction) -> None:
    *stack, new_id = _parse_stack(interaction.custom_id)
    logger.debug("SWITCH to %s over %s", new_id, stack)
    card_data = _card(new_id)
    embeds = _build_embeds(interaction.guild_id, card_data)
    ephemeral = interaction.message.flags & hikari.MessageFlag.EPHEMERAL
    # Public answers spawn a fresh ephemeral instead of editing in place.
    components = _build_components(card_data, False, stack if ephemeral else [])
    if ephemeral:
        await interaction.create_initial_response(
            hikari.ResponseType.MESSAGE_UPDATE, embeds=embeds, components=components
        )
        if interaction.message.id in EXPIRY:
            EXPIRY[interaction.message.id] = _idle_until()
        # Message outlived its watcher; re-arm on this click's fresh token.
        else:
            await _expire_components(interaction, interaction.message)
    else:
        await interaction.create_initial_response(
            hikari.ResponseType.MESSAGE_CREATE,
            embeds=embeds,
            components=components,
            flags=hikari.MessageFlag.EPHEMERAL,
        )
        await _expire_components(interaction)


async def make_public(interaction: hikari.ComponentInteraction) -> None:
    card_data = _card(int(interaction.custom_id[7:]))
    embeds = _build_embeds(interaction.guild_id, card_data)
    components = _build_components(card_data, True) if interaction.guild_id else []
    # Work around to delete the original ephemeral.
    await interaction.create_initial_response(
        hikari.ResponseType.MESSAGE_UPDATE,
        "...",
        embeds=[],
        components=[],
    )
    # Leave EXPIRY alone so any parked watcher exits via NotFoundError.
    _, message = await asyncio.gather(
        interaction.delete_initial_response(),
        bot.rest.execute_webhook(
            interaction.application_id,
            interaction.token,
            embeds=embeds,
            components=components,
        ),
    )
    await asyncio.sleep(COMPONENTS_TIMEOUT)
    try:
        await bot.rest.edit_webhook_message(
            interaction.application_id, interaction.token, message.id, components=[]
        )
    except hikari.NotFoundError:
        pass


def _split_text(s: str, limit: int) -> tuple[str, str]:
    if len(s) < limit:
        return s, ""
    index = s.rfind("\n", 0, limit)
    rindex = index + 1
    if index < 0:
        index = s.rfind(" ", 0, limit)
        rindex = index + 1
        if index < 0:
            index = limit
            rindex = index
    return s[:index], s[rindex:]


def _emoji(guild_emojis: dict[str, hikari.Snowflake], name: str) -> str:
    server_name = NAME_EMOJI_MAP.get(name, name)
    return f"<:{server_name}:{guild_emojis[name]}>"


def _replace_disciplines(guild_id: hikari.Snowflake | None, text: str) -> str:
    guild_emojis = EMOJIS.get(guild_id, {}) if guild_id else {}
    if not guild_emojis:
        return text
    return re.sub(
        f"\\[({'|'.join(guild_emojis.keys())})\\]",
        lambda x: _emoji(guild_emojis, x.group(1)),
        text,
    )


def _ruling_card(match: re.Match[str]) -> str:
    """Render {id|Name} or bare {Name} ruling tokens as italics."""
    name = match.group(1)
    card_id, pipe, rest = name.partition("|")
    if pipe and card_id.isdecimal():
        card = CARDS.get(int(card_id))
        name = card.unique_name if card else rest
    return f"*{name}*"


def _build_embeds(guild_id: hikari.Snowflake | None, card_data: krcg.Card) -> list[hikari.Embed]:
    codex_url = "https://codex-of-the-damned.org/en/card-search.html?" + urllib.parse.urlencode(
        {"card": card_data.full_name}
    )
    card_type = "/".join(card_data.types)
    color = COLOR_MAP.get(card_type, DEFAULT_COLOR)
    if isinstance(card_data, krcg.CryptCard):
        color = COLOR_MAP.get(card_data.clan, color)
    embed = hikari.Embed(title=card_data.unique_name, url=codex_url, color=color)
    parsed_url = urllib.parse.urlparse(card_data.url)
    image_url = parsed_url._replace(
        path=f"/bust/{datetime.datetime.now(datetime.UTC):%Y%m%d%H}" + parsed_url.path
    ).geturl()
    embed.set_image(image_url)
    if isinstance(card_data, krcg.LibraryCard) and card_data.burn_option:
        card_type += " (Burn Option)"
    embed.add_field(name="Type", value=card_type, inline=True)
    if isinstance(card_data, krcg.CryptCard):
        text = card_data.clan
        if card_data.capacity:
            text += f" - Capacity {card_data.capacity}"
        if card_data.group:
            text += f" - Group {card_data.group.removeprefix('G')}"
        embed.add_field(name="Clan", value=text, inline=True)
        if card_data.disciplines:
            guild_emojis = EMOJIS.get(guild_id, {}) if guild_id else {}
            disciplines = [
                f"<:{d}:{guild_emojis[d]}>" if d in guild_emojis else d
                for d in reversed(card_data.disciplines)
            ]
            embed.add_field(name="Disciplines", value=" ".join(disciplines), inline=False)
    elif isinstance(card_data, krcg.LibraryCard):
        if card_data.clan_requirement:
            embed.add_field(name="Clan", value="/".join(card_data.clan_requirement), inline=True)
        if card_data.cost:
            embed.add_field(
                name="Cost", value=f"{card_data.cost.value} {card_data.cost.type}", inline=True
            )
    # cards are marked <Card Name>, italics /like this/: both render as italics
    card_text = re.sub(r"<([^>]+)>", r"*\1*", card_data.text)
    card_text = re.sub(r"/([^/]+)/", r"*\1*", card_text)
    card_text = _replace_disciplines(guild_id, card_text)
    embed.add_field(
        name="Card Text",
        value=card_text,
        inline=False,
    )
    embed.set_footer(
        "Click the title to submit new rulings or rulings corrections",
        icon="https://static.krcg.org/dark-pack.png",
    )
    embeds = [embed]

    if card_data.banned or card_data.rulings:
        rulings = ""
        if card_data.banned:
            rulings += f"**BANNED since {card_data.banned}**\n"
        for ruling in card_data.rulings:
            ruling_text = re.sub(r"\{([^}]+)\}", _ruling_card, ruling.text)
            for reference in ruling.references:
                ruling_text = ruling_text.replace(
                    reference.text, f"[[{reference.label}]]({reference.url})"
                )
            rulings += f"- {ruling_text}\n"
        rulings = _replace_disciplines(guild_id, rulings)
        # Discord field value limit is 1024.
        if len(rulings) < 1024:
            embed.add_field(name="Rulings", value=rulings, inline=False)
        else:
            while rulings:
                part, rulings = _split_text(rulings, 4096)
                embeds.append(
                    hikari.Embed(
                        title=f"{card_data.unique_name} — Rulings",
                        color=color,
                        description=part,
                    )
                )
    logger.info("Displaying %s", card_data.full_name)
    logger.debug(
        "Embeds for %s: %s",
        card_data.full_name,
        [bot.entity_factory.serialize_embed(e) for e in embeds],
    )
    return embeds


def _card(card_id: int) -> krcg.Card:
    try:
        return CARDS[card_id]
    except KeyError:
        raise CommandFailed("This card is gone from the corpus: use the completion again!")


def _switch_id(stack: list[int], target: int) -> str:
    """Encode trail + target, dropping oldest frames past MAX_FRAMES."""
    frames = (stack + [target])[-MAX_FRAMES:]
    return SWITCH_PREFIX + "".join(f"{card_id:0{ID_WIDTH}d}" for card_id in frames)


def _parse_stack(custom_id: str) -> list[int]:
    """Decode switch-1 trail; check version before width/digits to reject old buttons."""
    if not custom_id.startswith(SWITCH_PREFIX):
        raise CommandFailed("This button is out of date: use the completion again!")
    digits = custom_id[len(SWITCH_PREFIX) :]
    if not digits or len(digits) % ID_WIDTH:
        raise CommandFailed("This button is out of date: use the completion again!")
    try:
        return [int(digits[i : i + ID_WIDTH]) for i in range(0, len(digits), ID_WIDTH)]
    except ValueError:
        raise CommandFailed("This button is out of date: use the completion again!")


def _build_components(
    card_data: krcg.Card, public: bool, stack: list[int] | None = None
) -> list[MessageActionRowBuilder]:
    # Cap at MAX_FRAMES - 1 so < Back and a ruling link never collide on ping-pong trails.
    stack = (stack or [])[-(MAX_FRAMES - 1) :]
    ret: list[MessageActionRowBuilder] = []
    row = bot.rest.build_message_action_row()

    def add(style: hikari.InteractiveButtonTypesT, custom_id: str, label: str) -> bool:
        nonlocal row
        if len(row.components) >= BUTTONS_PER_ROW:
            ret.append(row)
            row = bot.rest.build_message_action_row()
        if len(ret) >= MAX_ACTION_ROWS:
            return False
        if len(label) > LABEL_MAX:
            label = label[: LABEL_MAX - 1] + "…"
        row.add_interactive_button(style, custom_id, label=label)
        return True

    links = set()
    # Keep Make public and < Back first so they are never dropped.
    if not public:
        add(hikari.ButtonStyle.SUCCESS, f"public-{card_data.id}", "Make public")
    # Omit parent from links so both < Back and its ruling link can appear.
    if stack and not public:
        add(hikari.ButtonStyle.PRIMARY, _switch_id(stack[:-1], stack[-1]), "< Back")
    # Variants inherit the trail instead of extending it.
    for variant in sorted(card_data.variants, key=lambda v: v.suffix):
        links.add(variant.id)
        if not add(
            hikari.ButtonStyle.PRIMARY,
            _switch_id(stack, variant.id),
            "Base" if variant.type == krcg.models.Variant.Type.BASE else variant.suffix,
        ):
            logger.warning("%s: dropped variant buttons, no room", card_data.full_name)
            break
    # Ruling links start a new row and drop first when space runs out.
    if len(row.components):
        ret.append(row)
        row = bot.rest.build_message_action_row()
    for card in (card for r in card_data.rulings for card in r.cards):
        if card.id in links:
            continue
        links.add(card.id)
        if not add(
            hikari.ButtonStyle.SECONDARY,
            _switch_id(stack + [card_data.id], card.id),
            card.unique_name,
        ):
            logger.warning("%s: dropped ruling links, no room", card_data.full_name)
            break
    if len(row.components):
        ret.append(row)
    return ret


DEFAULT_COLOR = "#FFFFFF"
COLOR_MAP = {
    "Master": "#35624E",
    "Action": "#2A4A5D",
    "Action Modifier": "#4B4636",
    "Reaction": "#455773",
    "Combat": "#6C221C",
    "Retainer": "#9F613C",
    "Ally": "#413C50",
    "Equipment": "#806A61",
    "Political Action": "#805A3A",
    "Event": "#E85949",
    "Imbued": "#F0974F",
    "Power": "#BE5B47",
    "Conviction": "#A95743",
    "Abomination": "#30183C",
    "Ahrimane": "#868A91",
    "Akunanse": "#744F4E",
    "Baali": "#A73C38",
    "Banu Haqim": "#E9474A",
    "Blood Brother": "#B65A47",
    "Brujah": "#2C2D57",
    "Brujah antitribu": "#39282E",
    "Caitiff": "#582917",
    "Daughter of Cacophony": "#FCEF9B",
    "Gangrel": "#2C342E",
    "Gangrel antitribu": "#2A171A",
    "Gargoyle": "#574B45",
    "Giovanni": "#1F2229",
    "Guruhi": "#1F2229",
    "Harbinger of Skulls": "#A2A7A6",
    "Hecata": "#1F2229",
    "Ishtarri": "#865043",
    "Kiasyd": "#916D32",
    "Lasombra": "#C5A259",
    "Malkavian": "#C5A259",
    "Malkavian antitribu": "#C5A259",
    "Ministry": "#AB9880",
    "Nagaraja": "#D17D58",
    "Nosferatu": "#5C5853",
    "Nosferatu antitribu": "#442B23",
    "Osebo": "#6B5C47",
    "Pander": "#714225",
    "Ravnos": "#82292F",
    "Salubri": "#DA736E",
    "Salubri antitribu": "#D3CDC9",
    "Samedi": "#D28F3E",
    "Toreador": "#DF867F",
    "Toreador antitribu": "#C13B5E",
    "Tremere": "#3F2F45",
    "Tremere antitribu": "#3F2448",
    "True Brujah": "#A12F2E",
    "Tzimisce": "#67724C",
    "Ventrue": "#430F28",
    "Ventrue antitribu": "#5D4828",
}


COMMANDS_TO_REGISTER = {
    "card": card,
}
COMMANDS: dict[hikari.Snowflake, typing.Callable] = {}
COMPONENTS = {
    "public": make_public,
    "switch": switch_card,
}
