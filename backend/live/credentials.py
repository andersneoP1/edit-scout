import asyncio
import os
import sys
from typing import Protocol
from uuid import uuid4

from pydantic import SecretStr

from .quota import LiveError
from .store import LiveStore
from .youtube import YouTubeApiClient


class Vault(Protocol):
    def read(self) -> str | None: ...
    def save(self, key: str) -> None: ...
    def remove(self) -> None: ...


class WindowsVault:
    """Generic credential belonging to the current Windows user."""

    def __init__(self, target: str):
        self.target = target

    def read(self):
        if sys.platform != "win32":
            return None
        import pywintypes
        import win32cred

        try:
            record = win32cred.CredRead(self.target, win32cred.CRED_TYPE_GENERIC)
            value = record["CredentialBlob"]
            return value if isinstance(value, str) else value.decode("utf-16-le")
        except (pywintypes.error, UnicodeError) as exc:
            if getattr(exc, "winerror", None) == 1168:
                return None
            raise LiveError("storage") from None

    def save(self, key):
        if sys.platform != "win32":
            raise LiveError("storage")
        import pywintypes
        import win32cred

        try:
            win32cred.CredWrite(
                {
                    "TargetName": self.target,
                    "Type": win32cred.CRED_TYPE_GENERIC,
                    "UserName": "EditScout",
                    "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                    "CredentialBlob": key,
                }
            )
        except (pywintypes.error, UnicodeError):
            raise LiveError("storage") from None

    def remove(self):
        if sys.platform != "win32":
            return
        import pywintypes
        import win32cred

        try:
            win32cred.CredDelete(self.target, win32cred.CRED_TYPE_GENERIC)
        except (pywintypes.error, UnicodeError) as exc:
            if getattr(exc, "winerror", None) != 1168:
                raise LiveError("storage") from None


class CredentialStore:
    def __init__(
        self,
        store: LiveStore,
        client: YouTubeApiClient,
        vault: Vault | None = None,
        environment=None,
    ):
        self.store = store
        self.client = client
        self.lock = asyncio.Lock()
        self.environment = os.environ if environment is None else environment
        with store.transaction() as db:
            target = db.get("settings", "vault")
            if not target:
                target = uuid4().hex
                db.put("settings", "vault", target)
        self.vault = vault or WindowsVault("EditScout/YouTube/" + target)
        self.last_check = None

    def resolve(self):
        origin = self.store.get("settings", "credential")
        if origin == "windows":
            value = self.vault.read()
            if value:
                return "windows", SecretStr(value)
        elif origin != "off":
            value = self.environment.get("YOUTUBE_API_KEY", "").strip()
            if value:
                return "environment", SecretStr(value)
        return None, None

    def key(self):
        secret = self.resolve()[1]
        if not secret:
            raise LiveError("missing")
        return secret.get_secret_value()

    def status(self):
        try:
            source, _ = self.resolve()
        except LiveError:
            return {
                "source": None,
                "status": "storage",
                "available": False,
                "env": bool(self.environment.get("YOUTUBE_API_KEY")),
            }
        return {
            "source": source,
            "status": (self.last_check or "configured") if source else "missing",
            "available": bool(source),
            "env": bool(self.environment.get("YOUTUBE_API_KEY")),
        }

    async def check(self, candidate: SecretStr | None, save=False, use_env=False):
        async with self.lock:
            if use_env:
                key = self.environment.get("YOUTUBE_API_KEY", "").strip()
            else:
                key = candidate.get_secret_value().strip() if candidate is not None else self.key()
            if not key:
                raise LiveError("missing")
            try:
                await self.client.test(key)
            except LiveError as exc:
                if candidate is None and not use_env:
                    self.last_check = exc.code
                raise
            if save and (candidate is not None or use_env):
                if use_env:
                    self.vault.remove()
                else:
                    self.vault.save(key)
                with self.store.transaction() as db:
                    db.put("settings", "credential", "environment" if use_env else "windows")
            if save or (candidate is None and not use_env):
                self.last_check = "connected"
            return "connected"

    async def disconnect(self):
        async with self.lock:
            self.vault.remove()
            with self.store.transaction() as db:
                db.put("settings", "credential", "off")
                schedule = db.get("settings", "schedule")
                if schedule:
                    schedule["plan"].update(enabled=False, paused=False)
                    schedule.update(next_run=None, reason=None)
                    db.put("settings", "schedule", schedule)
            self.last_check = None
