"""Passcode authentication for the seller and admin route groups.

Passcodes come from the environment (``SELLER_PASSCODES``, comma-separated, and
``ADMIN_PASSCODE``), never from the database. A group declares its dependency in its
``__init__.py`` and it cascades to every route beneath it. Blank configuration fails closed:
no passcode is accepted until the organizer sets one.
"""

import hmac
from typing import Annotated

from env.event import env as event_env
from fastapi import Header, HTTPException


def _matches(provided: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(provided, expected)


async def require_seller(x_passcode: Annotated[str | None, Header()] = None) -> None:
    codes = event_env.seller_passcode_list()
    if x_passcode is None or not any(_matches(x_passcode, code) for code in codes):
        raise HTTPException(status_code=401, detail="A valid seller passcode is required.")


async def require_admin(x_passcode: Annotated[str | None, Header()] = None) -> None:
    if x_passcode is None or not _matches(x_passcode, event_env.admin_passcode):
        raise HTTPException(status_code=401, detail="A valid admin passcode is required.")
