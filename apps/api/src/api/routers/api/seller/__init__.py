"""Seller routes: creating, listing, editing and cancelling reservations.

Every route here requires a valid seller passcode (``X-Passcode`` header), declared once as the
group's access rule and cascading to all modules beneath it.
"""

from fastapi import Depends, params

from api.auth import require_seller

dependencies: tuple[params.Depends, ...] = (Depends(require_seller),)
