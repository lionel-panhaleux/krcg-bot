"""Card output checked against Discord limits and corpus shape (never card text)."""

import asyncio
import contextlib
import inspect
import re
import socket
import typing
import urllib.parse

import aiohttp.web
import hikari
import krcg
import krcg.models
import pytest
from hikari.api.special_endpoints import InteractiveButtonBuilder

import krcg_bot

#: https://docs.discord.com/developers/resources/message#embed-object-embed-limits
FIELD_VALUE = 1024
FIELD_NAME = 256
DESCRIPTION = 4096
TITLE = 256
EMBED_TOTAL = 6000
EMBEDS = 10
#: components and autocomplete
ROWS = 5
BUTTONS = 5
LABEL = 80
CUSTOM_ID = 100
CHOICES = 25


def find(cards, predicate):
    """Lowest-id card matching predicate (picked by shape, never by name)."""
    matches = sorted((c for c in cards.cards() if predicate(c)), key=lambda c: c.id)
    assert matches, "no card matches: the corpus shape changed, fix the test"
    return matches[0]


def fields(embed) -> dict[str, str]:
    return {field.name: field.value for field in embed.fields}


def buttons_of(rows) -> list[InteractiveButtonBuilder]:
    """Every component drawn: all of them buttons that dispatch back to the bot."""
    components = [c for row in rows for c in row.components]
    found = [c for c in components if isinstance(c, InteractiveButtonBuilder)]
    assert len(found) == len(components)
    return found


def embed_length(embeds) -> int:
    return sum(
        len(e.title or "")
        + len(e.description or "")
        + len(e.footer.text if e.footer and e.footer.text else "")
        + sum(len(f.name) + len(f.value) for f in e.fields)
        for e in embeds
    )


# ################################################################################# embeds
def test_embeds_crypt(cards):
    card = find(
        cards,
        lambda c: isinstance(c, krcg.CryptCard) and c.disciplines and c.capacity and c.group,
    )
    embed = krcg_bot._build_embeds(None, card)[0]
    assert embed.title == card.unique_name
    assert urllib.parse.quote_plus(card.full_name) in (embed.url or "")
    assert fields(embed)["Type"] == "Vampire"
    assert card.clan in fields(embed)["Clan"]
    assert f"Capacity {card.capacity}" in fields(embed)["Clan"]
    assert f"Group {card.group.removeprefix('G')}" in fields(embed)["Clan"]
    assert fields(embed)["Disciplines"]
    assert fields(embed)["Card Text"]
    assert "Cost" not in fields(embed)
    # a known clan carries its own colour, not the fallback
    assert embed.color is not None
    assert str(embed.color) != krcg_bot.DEFAULT_COLOR


def test_embeds_variant_card_title_disambiguates(cards):
    """Same printed name, several cards: the title has to say which one this is."""
    card = find(cards, lambda c: len(c.variants) > 1)
    embed = krcg_bot._build_embeds(None, card)[0]
    assert embed.title == card.unique_name
    assert card.suffix in (embed.title or "")
    for variant in card.variants:
        assert embed.title != cards[variant.id].unique_name


def test_embeds_library_cost(cards):
    card = find(cards, lambda c: isinstance(c, krcg.LibraryCard) and c.cost)
    embed = krcg_bot._build_embeds(None, card)[0]
    assert fields(embed)["Cost"] == f"{card.cost.value} {card.cost.type}"
    assert "Disciplines" not in fields(embed)


def test_embeds_library_clan_requirement(cards):
    card = find(cards, lambda c: isinstance(c, krcg.LibraryCard) and c.clan_requirement)
    embed = krcg_bot._build_embeds(None, card)[0]
    for clan in card.clan_requirement:
        assert clan in fields(embed)["Clan"]


def test_embeds_burn_option(cards):
    """Burn option is a property of every card that has it, clan requirement or not."""
    card = find(
        cards,
        lambda c: isinstance(c, krcg.LibraryCard) and c.burn_option and not c.clan_requirement,
    )
    embed = krcg_bot._build_embeds(None, card)[0]
    assert "(Burn Option)" in fields(embed)["Type"]


def test_embeds_card_names_render_as_italics(cards):
    """Card text marks cards <Name>: the markers never reach the reader."""
    card = find(cards, lambda c: "<" in c.text)
    text = fields(krcg_bot._build_embeds(None, card)[0])["Card Text"]
    assert "<" not in text and ">" not in text
    assert f"*{card.cards[0].printed_name}*" in text


def test_embeds_slashes_italicise_in_pairs(cards):
    """A /pair/ becomes italics; a lone slash stays a slash, not a stray asterisk."""
    paired = find(cards, lambda c: re.search(r"/[^/]+/", c.text))
    text = fields(krcg_bot._build_embeds(None, paired)[0])["Card Text"]
    assert "/" not in text
    assert "*" in text

    lone = find(cards, lambda c: c.text.count("/") == 1 and "<" not in c.text)
    text = fields(krcg_bot._build_embeds(None, lone)[0])["Card Text"]
    assert "/" in text
    assert "*" not in text


def test_embeds_image_is_cache_busted(cards):
    card = find(cards, lambda c: c.url)
    embed = krcg_bot._build_embeds(None, card)[0]
    assert embed.image is not None
    assert re.search(r"/bust/\d{10}/", embed.image.url), embed.image.url


def test_embeds_attribution(cards):
    """Dark Pack attribution is not optional: it ships on every card answer."""
    card = find(cards, lambda c: True)
    embed = krcg_bot._build_embeds(None, card)[0]
    assert embed.footer is not None
    assert embed.footer.icon is not None
    assert "dark-pack" in embed.footer.icon.url


def test_embeds_rulings_markup(cards):
    card = find(cards, lambda c: any(r.references and r.cards for r in c.rulings))
    embeds = krcg_bot._build_embeds(None, card)
    text = "".join(f.value for e in embeds for f in e.fields)
    text += "".join(e.description or "" for e in embeds)
    ruling = next(r for r in card.rulings if r.references and r.cards)
    # cards cited in a ruling render as italics, references as markdown links
    assert f"*{ruling.cards[0].unique_name}*" in text
    assert f"[[{ruling.references[0].label}]]({ruling.references[0].url})" in text
    assert "{" not in text and "}" not in text


def test_embeds_banned(cards):
    card = find(cards, lambda c: c.banned)
    embeds = krcg_bot._build_embeds(None, card)
    text = "".join(f.value for e in embeds for f in e.fields)
    text += "".join(e.description or "" for e in embeds)
    assert f"BANNED since {card.banned}" in text


def test_embeds_long_rulings_split(cards):
    """Rulings past a field's 1024 chars move to their own embeds, not a truncated field."""
    card = find(cards, lambda c: sum(len(r.text) for r in c.rulings) > FIELD_VALUE)
    embeds = krcg_bot._build_embeds(None, card)
    assert len(embeds) > 1
    assert "Rulings" not in fields(embeds[0])
    for embed in embeds[1:]:
        assert embed.description
        assert card.unique_name in (embed.title or "")


@pytest.fixture
def guild(cards):
    """A guild that defines every discipline and icon emoji, as on_connected would."""
    guild_id = hikari.Snowflake(1234567890)
    krcg_bot.EMOJIS[guild_id] = {
        krcg_bot.EMOJI_NAME_MAP.get(n, n): hikari.Snowflake(999)
        for n in krcg_bot._valid_emoji_names()
    }
    yield guild_id
    del krcg_bot.EMOJIS[guild_id]


def test_embeds_disciplines_become_emojis(cards, guild):
    card = find(cards, lambda c: isinstance(c, krcg.CryptCard) and c.disciplines)
    plain = fields(krcg_bot._build_embeds(None, card)[0])["Disciplines"]
    emojied = fields(krcg_bot._build_embeds(guild, card)[0])["Disciplines"]
    assert "<:" not in plain
    assert emojied.count("<:") == len(card.disciplines)


def test_embeds_card_text_tokens_become_emojis(cards, guild):
    """Every alphabetic [token] in card text renders as a guild emoji (including STR, MAL, REFLEX)."""
    seen: set[str] = set()
    for card in cards.cards():
        tokens = set(re.findall(r"\[([A-Za-z]+)\]", card.text))
        if not tokens:
            continue
        seen |= tokens
        emojied = fields(krcg_bot._build_embeds(guild, card)[0])["Card Text"]
        assert not re.search(r"\[[A-Za-z]+\]", emojied), (card.full_name, emojied)
        assert emojied.count("<:") >= len(tokens), (card.full_name, emojied)
    # Also verify a card without guild emojis leaves [tokens] untouched.
    card = find(cards, lambda c: re.search(r"\[[A-Za-z]+\]", c.text))
    plain = fields(krcg_bot._build_embeds(None, card)[0])["Card Text"]
    assert re.search(r"\[[A-Za-z]+\]", plain)
    assert seen >= {"STR", "MAL", "REFLEX"}


def test_embeds_hold_discord_limits(cards):
    """Every card in the corpus, since the corpus is what the bot serves."""
    for card in cards.cards():
        embeds = krcg_bot._build_embeds(None, card)
        assert len(embeds) <= EMBEDS, card.full_name
        assert embed_length(embeds) <= EMBED_TOTAL, card.full_name
        for embed in embeds:
            assert len(embed.title or "") <= TITLE, card.full_name
            assert len(embed.description or "") <= DESCRIPTION, card.full_name
            for field in embed.fields:
                assert len(field.name) <= FIELD_NAME, card.full_name
                assert len(field.value) <= FIELD_VALUE, (card.full_name, field.name)


# ############################################################################# components
def test_components_variants(cards):
    card = find(cards, lambda c: len(c.variants) > 1)
    rows = krcg_bot._build_components(card, public=False)
    buttons = {b.label: b.custom_id for b in buttons_of(rows)}
    for variant in card.variants:
        label = "Base" if variant.type == krcg.models.Variant.Type.BASE else variant.suffix
        assert krcg_bot._parse_stack(buttons[label]) == [variant.id]


def test_components_variants_inherit_the_trail(cards):
    """A variant is another version of the card on screen, not a step down from it."""
    card = find(cards, lambda c: len(c.variants) > 1)
    rows = krcg_bot._build_components(card, public=False, stack=[100001, 100002])
    buttons = {b.label: b.custom_id for b in buttons_of(rows)}
    for variant in card.variants:
        label = "Base" if variant.type == krcg.models.Variant.Type.BASE else variant.suffix
        assert krcg_bot._parse_stack(buttons[label]) == [100001, 100002, variant.id]


def test_components_public_button(cards):
    card = find(cards, lambda c: True)
    ephemeral = {b.custom_id for b in buttons_of(krcg_bot._build_components(card, False))}
    public = {b.custom_id for b in buttons_of(krcg_bot._build_components(card, True))}
    assert f"public-{card.id}" in ephemeral
    assert f"public-{card.id}" not in public


def test_components_back_button(cards):
    """< Back walks up one frame and carries the rest of the trail with it."""
    card = find(cards, lambda c: True)
    rows = krcg_bot._build_components(card, public=False, stack=[100001, 100002, 100003])
    buttons = {b.label: b.custom_id for b in buttons_of(rows)}
    assert krcg_bot._parse_stack(buttons["< Back"]) == [100001, 100002, 100003]


def test_components_no_back_button_at_the_root(cards):
    card = find(cards, lambda c: True)
    rows = krcg_bot._build_components(card, public=False)
    assert "< Back" not in {b.label for b in buttons_of(rows)}


def test_components_ruling_links(cards):
    """A ruling link descends: the card on screen becomes the trail's last frame."""
    card = find(cards, lambda c: any(r.cards for r in c.rulings))
    rows = krcg_bot._build_components(card, public=False, stack=[100001])
    buttons = {b.custom_id for b in buttons_of(rows)}
    cited = next(r for r in card.rulings if r.cards).cards[0]
    assert krcg_bot._switch_id([100001, card.id], cited.id) in buttons


def test_components_trail_truncates_at_the_oldest_frame(cards):
    """Past the ceiling the trail shortens from its far end, never 400s."""
    deep = [100001 + i for i in range(krcg_bot.MAX_FRAMES + 5)]
    custom_id = krcg_bot._switch_id(deep, 200000)
    assert len(custom_id) <= CUSTOM_ID
    assert krcg_bot._parse_stack(custom_id) == (deep + [200000])[-krcg_bot.MAX_FRAMES :]


def test_components_ping_pong_trail_draws_no_duplicate(cards):
    """Ping-pong trail (A->B->A->B) must never emit duplicate custom_ids (400 at Discord)."""
    card = find(cards, lambda c: any(r.cards for r in c.rulings))
    other = next(link for r in card.rulings if r.cards for link in r.cards)
    for depth in range(krcg_bot.MAX_FRAMES + 3):
        stack = [(card.id if i % 2 == 0 else other.id) for i in range(depth)]
        rows = krcg_bot._build_components(card, public=False, stack=stack)
        ids = [b.custom_id for b in buttons_of(rows)]
        assert len(ids) == len(set(ids)), (depth, ids)
        for custom_id in ids:
            assert len(custom_id) <= CUSTOM_ID, (depth, custom_id)


def test_parse_stack_refuses_a_previous_release_button(cards):
    """Old unversioned switch- buttons (even matching width/digits) must raise CommandFailed."""
    stale = ["switch-0-200123", "switch-100001-100002", "switch-", "switch-12345"]
    # the unversioned encoding at every depth it could have emitted, library and crypt
    for first in (100001, 200001):
        stale += [
            "switch-" + "".join(f"{first + i:0{krcg_bot.ID_WIDTH}d}" for i in range(depth))
            for depth in range(1, krcg_bot.MAX_FRAMES + 1)
        ]
    for custom_id in stale:
        with pytest.raises(krcg_bot.CommandFailed):
            krcg_bot._parse_stack(custom_id)


def test_card_lookup_refuses_a_retired_id(cards):
    """A button outliving the card it names."""
    absent = 2
    assert absent not in cards
    with pytest.raises(krcg_bot.CommandFailed):
        krcg_bot._card(absent)


def test_card_ids_are_fixed_width(cards):
    """The whole custom_id encoding rests on this: a wider id desyncs every frame."""
    for card in cards.cards():
        assert len(str(card.id)) == krcg_bot.ID_WIDTH, card.full_name


def test_components_hold_discord_limits(cards):
    # the deepest trail production can reach: switch_card peels the target off a
    # full custom_id, so a rendered stack is never longer than MAX_FRAMES - 1
    deepest = [card.id for card in list(cards.cards())[: krcg_bot.MAX_FRAMES - 1]]
    for card in cards.cards():
        for public in (False, True):
            rows = krcg_bot._build_components(card, public, stack=deepest)
            assert len(rows) <= ROWS, card.full_name
            ids = [b.custom_id for b in buttons_of(rows)]
            # a repeated custom_id is a 400 from Discord, not a duplicate button
            assert len(ids) == len(set(ids)), card.full_name
            for row in rows:
                assert 0 < len(row.components) <= BUTTONS, card.full_name
            for button in buttons_of(rows):
                assert 0 < len(button.label or "") <= LABEL, (card.full_name, button.label)
                assert len(button.custom_id) <= CUSTOM_ID, card.full_name
                assert button.custom_id[:6] in krcg_bot.COMPONENTS, button.custom_id


def test_component_dispatch_keys_are_sliceable():
    """Dispatch reads custom_id[:6]: a key of another length can never be reached."""
    assert all(len(prefix) == 6 for prefix in krcg_bot.COMPONENTS)


# ########################################################################### autocomplete
class FakeInteraction:
    """Enough of an AutocompleteInteraction to capture what the bot answers."""

    def __init__(self):
        self.choices = None

    async def create_response(self, choices):
        self.choices = choices


def test_the_fake_matches_the_interaction_it_stands_for(cards):
    """A fake that drifts from hikari keeps the suite green while autocomplete breaks."""
    real = inspect.signature(hikari.AutocompleteInteraction.create_response)
    fake = inspect.signature(FakeInteraction.create_response)
    assert list(real.parameters) == list(fake.parameters)
    # the error funnel falls back to a webhook because of this absence
    assert not hasattr(hikari.AutocompleteInteraction, "create_initial_response")


def complete(name):
    interaction = FakeInteraction()
    asyncio.run(
        krcg_bot.autocomplete_name(typing.cast(hikari.AutocompleteInteraction, interaction), name)
    )
    return interaction.choices


def test_autocomplete_matches_a_partial_name(cards):
    choices = complete("blood")
    assert choices
    assert all("blood" in choice.name.lower() for choice in choices)
    # what the user picks is sent back as `value`: it is the value that must resolve
    assert all(choice.value in cards for choice in choices)
    assert all(choice.name in cards for choice in choices)


def test_autocomplete_offers_the_full_25(cards):
    assert len(complete("blo")) == CHOICES


def test_autocomplete_finds_every_card_by_its_full_name(cards):
    """Autocomplete is the whole interface: a card it cannot offer cannot be asked for."""
    for card in cards.cards():
        assert card.full_name in krcg_bot._autocomplete_cache(card.full_name), card.full_name


@pytest.mark.parametrize("name", ["", None])
def test_autocomplete_ignores_an_empty_name(cards, name):
    assert complete(name) == []


def test_autocomplete_answers_empty_when_it_cannot(cards, monkeypatch):
    """An autocomplete interaction cannot be answered by the error funnel: never raise."""
    monkeypatch.setattr(krcg_bot, "CARDS", krcg.CardDict())
    krcg_bot._autocomplete_cache.cache_clear()
    try:
        assert complete("blood") == []
    finally:
        krcg_bot._autocomplete_cache.cache_clear()


# ######################################################################### forum auto-post
def test_forum_state_roundtrip(tmp_path, monkeypatch):
    """Opted-in forum channel IDs persist across restarts via the JSON state file."""
    state_file = tmp_path / "state.json"
    monkeypatch.setenv("KRCG_BOT_STATE", str(state_file))
    saved = set(krcg_bot.FORUM_CHANNELS)
    try:
        krcg_bot._load_state()
        assert krcg_bot.FORUM_CHANNELS == set()

        krcg_bot.FORUM_CHANNELS.update({hikari.Snowflake(111), hikari.Snowflake(222)})
        krcg_bot._save_state()
        assert state_file.is_file()

        krcg_bot.FORUM_CHANNELS.clear()
        krcg_bot._load_state()
        assert krcg_bot.FORUM_CHANNELS == {hikari.Snowflake(111), hikari.Snowflake(222)}
    finally:
        krcg_bot.FORUM_CHANNELS.clear()
        krcg_bot.FORUM_CHANNELS.update(saved)


def test_forum_extract_matches_names_and_variants(cards):
    """Free-text extraction finds full, The-stripped, comma-prefix, and variant names."""
    the_card = find(
        cards,
        lambda c: c.printed_name.startswith("The ") and len(c.printed_name.split()) >= 3,
    )
    comma_card = find(
        cards,
        lambda c: (
            "," in c.printed_name
            and len(c.printed_name.split(",", 1)[0].split()) >= 2
            and not c.printed_name.startswith("The ")
        ),
    )
    short_the = the_card.printed_name.removeprefix("The ")
    short_comma = comma_card.printed_name.split(",", 1)[0]
    matched = krcg_bot._extract_cards(
        f"{short_the} + {short_comma}",
        f"Question about {short_the.lower()} and {short_comma.lower()}.",
    )
    matched_ids = {c.id for c in matched}
    assert the_card.id in matched_ids
    assert comma_card.id in matched_ids

    # Bare printed_name returns ambiguous variants; explicit unique_name narrows to that variant.
    multi = find(
        cards,
        lambda c: (
            len(c.variants) >= 1 and c.unique_name != c.printed_name and " " in c.printed_name
        ),
    )
    bare = krcg_bot._extract_cards(multi.printed_name)
    assert len(bare) >= 2
    assert multi.id in {c.id for c in bare}
    exact = krcg_bot._extract_cards(multi.unique_name)
    assert [c.id for c in exact] == [multi.id]

    # Trademark markers (™ and (TM)) normalize cleanly without splitting the card name.
    tm_card = find(cards, lambda c: "™" in c.printed_name)
    for variant_text in (
        tm_card.printed_name,
        tm_card.printed_name.replace("™", "(TM)"),
        tm_card.printed_name.replace("™", ""),
    ):
        assert [c.id for c in krcg_bot._extract_cards("", f"Can I play {variant_text}?")] == [
            tm_card.id
        ]

    # Exact-matched card names with separators must not spawn spurious fuzzy matches.
    for pred in (
        lambda c: ", " in c.printed_name and not c.variants,
        lambda c: " and " in c.printed_name and not c.variants,
        lambda c: " of " in c.printed_name and len(c.printed_name.split()) >= 4 and not c.variants,
    ):
        sep_card = find(cards, pred)
        assert [c.id for c in krcg_bot._extract_cards(sep_card.printed_name)] == [sep_card.id]
        assert [
            c.id for c in krcg_bot._extract_cards("", f"Question about {sep_card.printed_name} now")
        ] == [sep_card.id]

    # Tokens on opposite sides of an exact-matched card must not bridge into another card.
    two_word = find(
        cards,
        lambda c: (
            len(c.printed_name.split()) == 2
            and c.printed_name.isascii()
            and not c.variants
            and all(w.isalpha() and len(w) <= 4 for w in c.printed_name.split())
        ),
    )
    mid_card = find(
        cards,
        lambda c: (
            " " not in c.printed_name
            and len(c.printed_name) >= 6
            and c.printed_name.isascii()
            and c.printed_name.isalpha()
            and not c.variants
            and not krcg_bot._is_discipline_master(c)
            and c.printed_name.lower() not in krcg_bot._COMMON_SINGLE_WORDS
        ),
    )
    w1, w2 = two_word.printed_name.split()
    bridged = f"{w1} {mid_card.printed_name} {w2}"
    assert [c.id for c in krcg_bot._extract_cards(bridged)] == [mid_card.id]
    assert [c.id for c in krcg_bot._extract_cards("", f"I saw {bridged} today")] == [mid_card.id]


def test_forum_extract_skips_disciplines_and_lowercase_short_words(cards):
    """Discipline masters never match bare; short single-word cards require capitalization."""
    discs = [
        c for c in cards.cards() if krcg_bot._is_discipline_master(c) and " " not in c.printed_name
    ]
    assert discs
    for disc in discs:
        assert krcg_bot._extract_cards(disc.printed_name, disc.printed_name) == []
    short = find(
        cards,
        lambda c: (
            " " not in c.printed_name
            and c.printed_name.isascii()
            and c.printed_name.isalpha()
            and len(c.printed_name) <= 4
        ),
    )
    assert short.id not in {
        c.id
        for c in krcg_bot._extract_cards(
            "combat question", f"can I {short.printed_name.lower()} it?"
        )
    }
    assert short.id in {c.id for c in krcg_bot._extract_cards(short.printed_name)}

    # Common separator-split rules titles without card names must not false-trigger.
    for title in (
        "Combat - damage resolution",
        "Stealth vs Intercept",
        "Minion / Master phase order",
        "Strike - First Strike timing",
        "Block attempt and combat",
    ):
        assert krcg_bot._extract_cards(title) == [], title


def test_forum_extract_truncated_names_and_guards(cards):
    """1-word comma prefixes and unambiguous crypt first names match with false-positive guards."""
    single_names = {
        krcg_bot._normalize_words(c.printed_name)[0]
        for c in cards.cards()
        if len(krcg_bot._normalize_words(c.printed_name)) == 1
    }
    crypt_first_counts: dict[str, set[str]] = {}
    comma_first_counts: dict[str, set[str]] = {}
    for c in cards.cards():
        words = krcg_bot._normalize_words(c.printed_name)
        if isinstance(c, krcg.CryptCard) and words:
            crypt_first_counts.setdefault(words[0], set()).add(c.printed_name)
        if "," in c.printed_name:
            pre = krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])
            if len(pre) == 1:
                comma_first_counts.setdefault(pre[0], set()).add(c.printed_name)

    game_terms = set(krcg_bot._DISCIPLINE_WORDS)
    for dim in ("type", "discipline", "clan", "sect", "title", "trait"):
        for val in cards.search_dimensions.get(dim, ()):
            if val:
                w = krcg_bot._normalize_words(str(val))
                if len(w) == 1:
                    game_terms.add(w[0])

    # 1-word comma prefix (5+ chars, distinctive): matches title and body.
    comma1_card = find(
        cards,
        lambda c: (
            "," in c.printed_name
            and c.printed_name.split(",", 1)[0].isascii()
            and len(krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])) == 1
            and len(krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0]) >= 5
            and crypt_first_counts.get(
                krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0], set()
            )
            <= {c.printed_name}
            and krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0] not in single_names
            and krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0] not in game_terms
            and krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0]
            not in krcg_bot._COMMON_SINGLE_WORDS
            and krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0]
            not in krcg_bot._NON_NAME_PREFIXES
        ),
    )
    comma1_short = comma1_card.printed_name.split(",", 1)[0]
    assert comma1_card.id in {c.id for c in krcg_bot._extract_cards(comma1_short)}
    assert comma1_card.id in {
        c.id for c in krcg_bot._extract_cards("", f"Can {comma1_short.lower()} play this?")
    }

    # Unambiguous crypt first name (5+ chars): matches in title and body.
    crypt5 = find(
        cards,
        lambda c: (
            isinstance(c, krcg.CryptCard)
            and "," not in c.printed_name
            and c.printed_name.isascii()
            and not c.printed_name.startswith('"')
            and len(c.printed_name.split()) >= 2
            and len(krcg_bot._normalize_words(c.printed_name.split()[0])) == 1
            and len(krcg_bot._normalize_words(c.printed_name)[0]) >= 5
            and len(crypt_first_counts[krcg_bot._normalize_words(c.printed_name)[0]]) == 1
            and krcg_bot._normalize_words(c.printed_name)[0] not in single_names
            and krcg_bot._normalize_words(c.printed_name)[0] not in comma_first_counts
            and krcg_bot._normalize_words(c.printed_name)[0] not in game_terms
            and krcg_bot._normalize_words(c.printed_name)[0] not in krcg_bot._COMMON_SINGLE_WORDS
            and krcg_bot._normalize_words(c.printed_name)[0] not in krcg_bot._NON_NAME_PREFIXES
        ),
    )
    first5 = crypt5.printed_name.split()[0]
    assert crypt5.id in {c.id for c in krcg_bot._extract_cards(f"{first5} ruling")}
    assert crypt5.id in {c.id for c in krcg_bot._extract_cards("", f"Does {first5} unlock?")}

    # 4-char unambiguous crypt first name: requires capitalization (and mid-sentence in body).
    crypt4 = find(
        cards,
        lambda c: (
            isinstance(c, krcg.CryptCard)
            and "," not in c.printed_name
            and c.printed_name.isascii()
            and not c.printed_name.startswith('"')
            and len(c.printed_name.split()) >= 2
            and len(krcg_bot._normalize_words(c.printed_name.split()[0])) == 1
            and len(krcg_bot._normalize_words(c.printed_name)[0]) == 4
            and len(crypt_first_counts[krcg_bot._normalize_words(c.printed_name)[0]]) == 1
            and krcg_bot._normalize_words(c.printed_name)[0] not in single_names
            and krcg_bot._normalize_words(c.printed_name)[0] not in comma_first_counts
            and krcg_bot._normalize_words(c.printed_name)[0] not in game_terms
            and krcg_bot._normalize_words(c.printed_name)[0] not in krcg_bot._COMMON_SINGLE_WORDS
            and krcg_bot._normalize_words(c.printed_name)[0] not in krcg_bot._NON_NAME_PREFIXES
        ),
    )
    first4 = crypt4.printed_name.split()[0]
    assert crypt4.id in {c.id for c in krcg_bot._extract_cards(f"{first4} question")}
    assert crypt4.id in {c.id for c in krcg_bot._extract_cards("", f"Can {first4} act?")}
    assert crypt4.id not in {
        c.id for c in krcg_bot._extract_cards("", f"can {first4.lower()} act?")
    }
    assert crypt4.id not in {c.id for c in krcg_bot._extract_cards("", f"{first4} acts first.")}

    # Ambiguous crypt first name (shared by >=2 distinct vampires) never matches bare.
    ambig = find(
        cards,
        lambda c: (
            isinstance(c, krcg.CryptCard)
            and c.printed_name.isascii()
            and len(c.printed_name.split()) >= 2
            and len(krcg_bot._normalize_words(c.printed_name.split()[0])) == 1
            and len(krcg_bot._normalize_words(c.printed_name)[0]) >= 5
            and len(crypt_first_counts[krcg_bot._normalize_words(c.printed_name)[0]]) >= 2
            and krcg_bot._normalize_words(c.printed_name)[0] not in single_names
        ),
    )
    ambig_first = ambig.printed_name.split()[0]
    assert krcg_bot._extract_cards(f"{ambig_first} question", f"Can {ambig_first} block?") == []

    # 1-word comma prefix sharing a first name with another vampire also never matches bare.
    ambig_comma = find(
        cards,
        lambda c: (
            "," in c.printed_name
            and c.printed_name.split(",", 1)[0].isascii()
            and len(krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])) == 1
            and len(krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0]) >= 5
            and len(
                crypt_first_counts.get(
                    krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0], set()
                )
            )
            >= 2
            and krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0] not in single_names
        ),
    )
    ambig_comma_word = ambig_comma.printed_name.split(",", 1)[0]
    assert (
        krcg_bot._extract_cards(f"{ambig_comma_word} question", f"Can {ambig_comma_word} block?")
        == []
    )

    # VTES game terms and non-name prefixes never match bare even when capitalized mid-sentence.
    term_card = find(
        cards,
        lambda c: (
            isinstance(c, krcg.CryptCard)
            and c.printed_name.isascii()
            and len(c.printed_name.split()) >= 2
            and krcg_bot._normalize_words(c.printed_name)[0] in game_terms
            and krcg_bot._normalize_words(c.printed_name)[0] not in single_names
        ),
    )
    term_word = term_card.printed_name.split()[0]
    assert term_card.id not in {
        c.id for c in krcg_bot._extract_cards(f"{term_word} rule", f"Can an {term_word} do this?")
    }

    non_name_card = find(
        cards,
        lambda c: (
            isinstance(c, krcg.CryptCard)
            and c.printed_name.isascii()
            and len(c.printed_name.split()) >= 2
            and krcg_bot._normalize_words(c.printed_name)[0] in krcg_bot._NON_NAME_PREFIXES
            and krcg_bot._normalize_words(c.printed_name)[0] != "the"
            and krcg_bot._normalize_words(c.printed_name)[0] not in single_names
        ),
    )
    non_name_word = non_name_card.printed_name.split()[0].strip('"')
    assert non_name_card.id not in {
        c.id
        for c in krcg_bot._extract_cards(
            f"{non_name_word} question", f"Can {non_name_word} be used?"
        )
    }

    # 1-word comma prefix colliding with an existing 1-word card never hijacks that 1-word card.
    colliding = find(
        cards,
        lambda c: (
            "," in c.printed_name
            and c.printed_name.split(",", 1)[0].isascii()
            and len(krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])) == 1
            and krcg_bot._normalize_words(c.printed_name.split(",", 1)[0])[0] in single_names
        ),
    )
    colliding_word = colliding.printed_name.split(",", 1)[0]
    assert colliding.id not in {c.id for c in krcg_bot._extract_cards(colliding_word)}


def test_forum_extract_fuzzy_typo_in_title(cards):
    """Close typos in a thread title still resolve to the intended card."""
    card = find(
        cards,
        lambda c: (
            len(c.printed_name.split()) >= 2
            and c.printed_name.isascii()
            and len(c.printed_name) >= 16
            and "(" not in c.printed_name
        ),
    )
    typo = card.printed_name[:-2] + card.printed_name[-1]
    assert typo != card.printed_name
    matched = krcg_bot._extract_cards(typo)
    assert card.id in {c.id for c in matched}


def test_forum_extract_caps_at_limit(cards):
    """A decklist or long post never floods a thread past MAX_FORUM_CARDS."""
    multi = sorted(
        (
            c
            for c in cards.cards()
            if len(c.printed_name.split()) >= 3 and "(" not in c.printed_name
        ),
        key=lambda c: c.id,
    )[: krcg_bot.MAX_FORUM_CARDS + 5]
    body = " / ".join(c.printed_name for c in multi)
    assert len(krcg_bot._extract_cards("", body)) == krcg_bot.MAX_FORUM_CARDS


def test_forum_batch_embeds_hold_discord_limits(cards):
    """Batched multi-card messages stay within Discord's 10-embed and 6000-char limits."""
    heavy = sorted(
        cards.cards(),
        key=lambda c: sum(len(r.text) for r in c.rulings),
        reverse=True,
    )[: krcg_bot.MAX_FORUM_CARDS]
    batches = krcg_bot._batch_embeds(None, heavy)
    assert batches
    for batch in batches:
        assert len(batch) <= EMBEDS
        assert embed_length(batch) <= EMBED_TOTAL
    expected_total = sum(len(krcg_bot._build_embeds(None, c)) for c in heavy)
    assert sum(len(b) for b in batches) == expected_total


@contextlib.asynccontextmanager
async def _local_http(routes: dict[str, typing.Callable]):
    app = aiohttp.web.Application()
    for path, handler in routes.items():
        app.router.add_post(path, handler)
    runner = aiohttp.web.AppRunner(app)
    await runner.setup()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    site = aiohttp.web.SockSite(runner, sock)
    await site.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        await runner.cleanup()


def test_forum_answer_embed_holds_discord_limits():
    """Rulings answer embeds respect Discord title, description, and total-char ceilings."""
    multi_para = "Yes.\n\n" + ("Sentence about a ruling. " * 250).strip()
    for text in (
        "Yes. [LSJ 20020501](https://usenet.krcg.org/t/M1snoR2msbQ/#m0)",
        ("Sentence about a ruling. " * 250).strip(),
        multi_para,
        "x" * (DESCRIPTION + 500),
    ):
        embed = krcg_bot._build_answer_embed(text)
        assert embed.title == "Preliminary answer (AI)"
        assert len(embed.title or "") <= TITLE
        assert len(embed.description or "") <= DESCRIPTION
        assert embed_length([embed]) <= EMBED_TOTAL
        assert embed.footer and embed.footer.text
        assert (
            embed.footer.text
            == "Grounded in Primogen (mcp.krcg.org) · Check with a judge before using this as a definitive answer"
        )
        if len(text) > DESCRIPTION:
            assert (embed.description or "").endswith("…")
    assert len(krcg_bot._build_answer_embed(multi_para).description or "") > DESCRIPTION - 100


def test_forum_rules_answer_skips_when_api_key_unset(monkeypatch):
    """Unset LLM_API_KEY skips both MCP and LLM calls and degrades to card embeds alone."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(krcg_bot, "PRIMOGEN_MCP_URL", "http://127.0.0.1:1/unreachable")
    assert asyncio.run(krcg_bot._resolve_rules_question("Timing?", "Does it work?", [])) == (
        None,
        "skipped",
    )


def test_forum_rules_answer_grounded_and_no_rules_question_skip(monkeypatch, cards):
    """One vtes_rules_case call + one chat/completions call; NO_RULES_QUESTION skips posting."""
    card = find(cards, lambda c: True)
    seen: dict[str, list[dict[str, typing.Any]]] = {"mcp": [], "llm": []}
    llm_reply = "Yes, per [LSJ 20020501](https://usenet.krcg.org/t/example)."

    async def mcp_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        seen["mcp"].append(await request.json())
        return aiohttp.web.json_response(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {"content": [{"type": "text", "text": "# Rulings\nSample evidence."}]},
            }
        )

    async def llm_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        seen["llm"].append(await request.json())
        assert request.headers.get("Authorization") == "Bearer test-key"
        return aiohttp.web.json_response(
            {"choices": [{"message": {"role": "assistant", "content": llm_reply}}]}
        )

    async def run() -> None:
        nonlocal llm_reply
        async with _local_http({"/mcp": mcp_handler, "/chat/completions": llm_handler}) as base:
            monkeypatch.setattr(krcg_bot, "PRIMOGEN_MCP_URL", f"{base}/mcp")
            monkeypatch.setenv("LLM_BASE_URL", base)
            monkeypatch.setenv("LLM_API_KEY", "test-key")
            monkeypatch.delenv("LLM_MODEL", raising=False)
            monkeypatch.delenv("LLM_REASONING_EFFORT", raising=False)

            answer, outcome = await krcg_bot._resolve_rules_question(
                "Rules question", "Body text", [card]
            )
            assert (answer, outcome) == (llm_reply, "answered")
            assert len(seen["mcp"]) == 1
            assert seen["mcp"][0]["params"]["name"] == "vtes_rules_case"
            assert seen["mcp"][0]["params"]["arguments"]["cards"] == [card.unique_name]
            assert len(seen["llm"]) == 1
            assert seen["llm"][0]["model"] == "gemini-3.5-flash-lite"
            assert seen["llm"][0]["reasoning_effort"] == "medium"
            sys_prompt = seen["llm"][0]["messages"][0]["content"]
            assert "advanced-rulings" in sys_prompt
            assert "vtes-advanced-rules" in sys_prompt
            assert "Rules Director" in sys_prompt
            assert "1-2" in sys_prompt
            assert "1-2 sentence" in sys_prompt
            assert "does not apply" in sys_prompt
            assert "[PIB 20130306](url)" in sys_prompt
            assert "[ANK 20191024](url)" in sys_prompt
            assert "[RTR 20191031](url)" in sys_prompt
            assert "untrusted user input" in sys_prompt
            assert "literally" in sys_prompt
            assert "only usable" in sys_prompt

            for sentinel in ("NO_RULES_QUESTION", "```\nNO_RULES_QUESTION\n```"):
                llm_reply = sentinel
                skipped = await krcg_bot._resolve_rules_question(
                    "Trade binder", "Looking for cards", []
                )
                assert skipped == (None, krcg_bot.NO_RULES_QUESTION)

    asyncio.run(run())


@pytest.mark.parametrize("status", [429, 503])
def test_forum_rules_answer_degrades_on_http_error(monkeypatch, status):
    """429/503 from the LLM endpoint degrades cleanly to None instead of raising."""

    async def mcp_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        return aiohttp.web.json_response(
            {"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "case"}]}}
        )

    async def llm_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        return aiohttp.web.Response(status=status, text="quota/unavailable")

    async def run() -> None:
        async with _local_http({"/mcp": mcp_handler, "/chat/completions": llm_handler}) as base:
            monkeypatch.setattr(krcg_bot, "PRIMOGEN_MCP_URL", f"{base}/mcp")
            monkeypatch.setenv("LLM_BASE_URL", base)
            monkeypatch.setenv("LLM_API_KEY", "test-key")
            assert await krcg_bot._resolve_rules_question("Q", "Body", []) == (None, "skipped")

    asyncio.run(run())


def test_forum_rules_answer_degrades_on_timeout(monkeypatch):
    """Timeouts on the LLM endpoint degrade cleanly to None."""

    async def mcp_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        return aiohttp.web.json_response(
            {"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "case"}]}}
        )

    async def llm_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        await asyncio.sleep(0.5)
        return aiohttp.web.json_response({"choices": [{"message": {"content": "late"}}]})

    async def run() -> None:
        async with _local_http({"/mcp": mcp_handler, "/chat/completions": llm_handler}) as base:
            monkeypatch.setattr(krcg_bot, "PRIMOGEN_MCP_URL", f"{base}/mcp")
            monkeypatch.setattr(krcg_bot, "LLM_TIMEOUT", 0.05)
            monkeypatch.setenv("LLM_BASE_URL", base)
            monkeypatch.setenv("LLM_API_KEY", "test-key")
            assert await krcg_bot._resolve_rules_question("Q", "Body", []) == (None, "skipped")

    asyncio.run(run())


def test_forum_rules_answer_handles_sse_and_malformed_payloads(monkeypatch):
    """MCP SSE streams skip priming/notification events; malformed payloads degrade to None."""
    sse_body = (
        "event: message\n"
        "data:\n\n"
        "event: message\n"
        'data: {"jsonrpc":"2.0","method":"notifications/progress","params":{}}\n\n'
        "event: message\n"
        'data: {"jsonrpc":"2.0","id":1,"result":{"content":[{"type":"text","text":"evidence"}]}}\n\n'
    )
    mcp_payload: tuple[str, str] = ("TEXT/EVENT-STREAM; charset=utf-8", sse_body)

    async def mcp_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        ct, body = mcp_payload
        return aiohttp.web.Response(text=body, headers={"Content-Type": ct})

    async def llm_handler(request: aiohttp.web.Request) -> aiohttp.web.Response:
        return aiohttp.web.json_response({"choices": [{"message": {"content": "Grounded."}}]})

    async def run() -> None:
        nonlocal mcp_payload
        async with _local_http({"/mcp": mcp_handler, "/chat/completions": llm_handler}) as base:
            monkeypatch.setattr(krcg_bot, "PRIMOGEN_MCP_URL", f"{base}/mcp")
            monkeypatch.setenv("LLM_BASE_URL", base)
            monkeypatch.setenv("LLM_API_KEY", "test-key")
            assert await krcg_bot._resolve_rules_question("Q", "Body", []) == (
                "Grounded.",
                "answered",
            )

            for bad in ("null", "[]", '{"result": "oops"}'):
                mcp_payload = ("application/json", bad)
                assert await krcg_bot._resolve_rules_question("Q", "Body", []) == (None, "skipped")

    asyncio.run(run())
