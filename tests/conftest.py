import asyncio
import base64
import contextlib
import os
import unittest.mock

import pytest

# GatewayBot.__init__ parses DISCORD_TOKEN at import; assemble synthetically
# with join so secret scanners never flag a token-shaped literal.
os.environ["DISCORD_TOKEN"] = ".".join(
    (
        base64.b64encode(b"123456789012345678").decode(),
        "GaBcDe",
        "FgHiJkLmNoPqRsTuVwXyZ1234567890abcdefg",
    )
)

import krcg
import krcg.loader

import krcg_bot


def _no_fallback(*args, **kwargs):
    raise AssertionError(
        "krcg.load_online fell back to local data: the KRCG static server did not answer, "
        "and the suite must not pass against anything but the corpus the bot serves"
    )


# All local krcg loaders that load_online falls back to silently.
LOCAL_LOADERS = [
    (krcg, "load"),
    (krcg, "load_local"),
    (krcg.loader, "load"),
    (krcg.loader, "load_local"),
]


@pytest.fixture(scope="session")
def cards() -> krcg.CardDict:
    """Live corpus via load_online, failing loud if any local fallback is called."""
    with contextlib.ExitStack() as stack:
        for target, name in LOCAL_LOADERS:
            stack.enter_context(unittest.mock.patch.object(target, name, _no_fallback))
        asyncio.run(krcg_bot.load_cards())
    return krcg_bot.CARDS
