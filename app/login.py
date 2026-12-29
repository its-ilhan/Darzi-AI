"""The studio's password and sessions. Only a salted hash of the password is stored."""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

COOKIE = "darzi_studio"
SESSION_DAYS = 30
MIN_LENGTH = 8


class LoginError(ValueError):
    """The message is shown to the user."""


def _hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()


class StudioLogin:
    def __init__(self, data_dir: Path, env_password: str = ""):
        self.path = Path(data_dir) / "studio_login.json"
        self.env_password = env_password
        self._lock = threading.Lock()
        try:
            self._saved = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self._saved, dict) or not isinstance(self._saved.get("secret"), str):
                raise ValueError
        except (OSError, ValueError):
            self._saved = {"secret": secrets.token_hex(32)}
            self._write()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._saved), encoding="utf-8")
        os.replace(tmp, self.path)

    @property
    def fixed(self) -> bool:
        """Set in .env, so it can't be changed on screen."""
        return bool(self.env_password)

    @property
    def is_set(self) -> bool:
        return self.fixed or bool(self._saved.get("hash"))

    def check(self, password: str) -> bool:
        if self.fixed:
            return hmac.compare_digest(password.encode("utf-8"), self.env_password.encode("utf-8"))
        if not self.is_set:
            return False
        return hmac.compare_digest(_hash(password, self._saved["salt"]), self._saved["hash"])

    def set_password(self, password: str, first_time: bool = False) -> None:
        if self.fixed:
            raise LoginError("The password is set in .env (STUDIO_PASSWORD). Change it there.")
        if len(password) < MIN_LENGTH:
            raise LoginError(f"Use at least {MIN_LENGTH} characters.")
        if len(password) > 200:
            raise LoginError("That password is too long.")
        with self._lock:
            if first_time and self.is_set:
                raise LoginError("There is a password already.")
            salt = secrets.token_hex(16)
            # A new secret signs everyone out
            self._saved = {"secret": secrets.token_hex(32), "salt": salt, "hash": _hash(password, salt)}
            self._write()

    def _sign(self, text: str) -> str:
        key = self._saved["secret"] + "|" + (self.env_password or self._saved.get("hash", ""))
        return hmac.new(key.encode("utf-8"), text.encode("utf-8"), hashlib.sha256).hexdigest()

    def new_session(self) -> str:
        text = f"{int(time.time()) + SESSION_DAYS * 86400}.{secrets.token_hex(8)}"
        return f"{text}.{self._sign(text)}"

    def valid(self, token: str | None) -> bool:
        if not token or not self.is_set or token.count(".") != 2 or not token.isascii():
            return False
        text, _, signature = token.rpartition(".")
        if not hmac.compare_digest(signature, self._sign(text)):
            return False
        return text.split(".")[0].isdigit() and int(text.split(".")[0]) > time.time()
