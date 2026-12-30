"""Fail-closed production configuration; local HTTP remains development only."""

import ipaddress
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit

from sqlalchemy.engine import make_url

DEFAULT_ORIGINS = (
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"
)
DEFAULT_DATABASE_URL = "sqlite:///./velvet.db"
_ORIGIN_ERROR = "Production requires explicit canonical HTTPS origins in ALLOWED_ORIGINS."
_DATABASE_ERROR = "Production requires an explicit PostgreSQL DATABASE_URL with a host, user, password and database."
_DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


@dataclass(frozen=True, slots=True)
class Settings:
    environment: Literal["development", "production"]
    database_url: str = field(repr=False)
    cookie_secure: bool
    allowed_origins: frozenset[str]
    allowed_authorities: frozenset[str]

    @property
    def production(self) -> bool:
        return self.environment == "production"


def _bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes"}:
        return True
    if normalized in {"0", "false", "no"}:
        return False
    raise RuntimeError("COOKIE_SECURE must be true or false.")


def _canonical_https_authority(origin: str) -> str:
    # Browser Origin serialization contains no path, credentials, query,
    # fragment, wildcard, default port or ambiguous host spelling.
    if not origin.isascii() or any(ord(char) <= 32 or ord(char) == 127 for char in origin) or any(
        char in origin for char in ("*", chr(92), "@", "?", "#")
    ):
        raise RuntimeError(_ORIGIN_ERROR)
    try:
        parts = urlsplit(origin)
        port = parts.port
        host = parts.hostname
    except ValueError:
        raise RuntimeError(_ORIGIN_ERROR) from None
    if (parts.scheme != "https" or not host or parts.path or parts.query or parts.fragment
            or parts.username is not None or parts.password is not None or port == 0):
        raise RuntimeError(_ORIGIN_ERROR)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if len(host) > 253 or any(not _DNS_LABEL.fullmatch(label) for label in host.split(".")):
            raise RuntimeError(_ORIGIN_ERROR) from None
        authority = host
    else:
        authority = f"[{ip}]" if ip.version == 6 else str(ip)
    if port is not None and port != 443:
        authority += f":{port}"
    if origin != "https://" + authority:
        raise RuntimeError(_ORIGIN_ERROR)
    return authority


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    environment = env.get("APP_ENV", "development").strip().lower()
    if environment not in {"development", "production"}:
        raise RuntimeError("APP_ENV must be development or production.")
    production = environment == "production"
    cookie_secure = _bool(env.get("COOKIE_SECURE", "false"))
    if production and not cookie_secure:
        raise RuntimeError("Production requires COOKIE_SECURE=true.")

    raw_origins = env.get("ALLOWED_ORIGINS", "" if production else DEFAULT_ORIGINS)
    origins = frozenset(value.strip() for value in raw_origins.split(",") if value.strip())
    if production:
        if not origins:
            raise RuntimeError(_ORIGIN_ERROR)
        authorities = frozenset(_canonical_https_authority(origin) for origin in origins)
    else:
        # Preserve the existing loopback development workflow and custom local
        # preview ports. The strict public deployment policy is opt-in.
        origins = frozenset(origin.rstrip("/") for origin in origins)
        authorities = frozenset()

    database_url = env.get("DATABASE_URL", "" if production else DEFAULT_DATABASE_URL)
    try:
        parsed = make_url(database_url)
    except Exception:
        # Neither the raw URL nor a parser error is safe to log: both can
        # contain credentials. Do not retain an exception traceback chain.
        raise RuntimeError(_DATABASE_ERROR if production else "Invalid DATABASE_URL.") from None
    if production and (parsed.drivername not in {"postgresql", "postgresql+psycopg"}
                       or not parsed.host or not parsed.username or not parsed.password or not parsed.database):
        raise RuntimeError(_DATABASE_ERROR)
    return Settings(environment, database_url, cookie_secure, origins, authorities)


settings = load_settings()
