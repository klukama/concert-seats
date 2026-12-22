"""Admin routes: overview, full reservation list and CSV export.

Every route here requires the admin passcode (``X-Passcode`` header), declared once as the
group's access rule and cascading to all modules beneath it.
"""

from fastapi import Depends, params

from api.auth import require_admin

dependencies: tuple[params.Depends, ...] = (Depends(require_admin),)
