"""Settings for the concert seat reservation feature."""

from env._base import BaseEnv


class Env(BaseEnv):
    # The venue layout file, relative to the repo root unless absolute. Editing it changes the
    # seating chart without any database migration; the API reloads it when the file changes.
    event_config_path: str = "event.config.json"
    # Comma-separated passcodes that unlock seller endpoints. Blank means no seller can sign in.
    seller_passcodes: str = ""
    # The passcode that unlocks admin endpoints (CSV export, overview, QR codes).
    admin_passcode: str = ""

    def seller_passcode_list(self) -> list[str]:
        return [code.strip() for code in self.seller_passcodes.split(",") if code.strip()]


env = Env()
