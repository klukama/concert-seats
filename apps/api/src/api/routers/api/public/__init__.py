"""Public routes: the seating chart with free/reserved status, served without a passcode.

Status only. Customer names and ticket numbers are never served from this group.
"""

from fastapi import params

dependencies: tuple[params.Depends, ...] = ()
