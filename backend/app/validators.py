import ipaddress
import re
import socket
from urllib.parse import urlsplit

RESERVED_ALIASES = frozenset({"api", "docs", "redoc", "health", "r", "auth", "openapi.json", "static", "admin"})
ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,31}$")
BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")
MAX_URL_LENGTH = 2048


def validate_alias(alias: str) -> str:
    if alias.lower() in RESERVED_ALIASES:
        raise ValueError(f"'{alias}' is a reserved word and cannot be used as an alias")
    if not ALIAS_RE.fullmatch(alias):
        raise ValueError("Alias must be 3-32 chars of letters, digits, '-' or '_' and start with a letter or digit")
    return alias


def _parse_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    try:
        # inet_aton also accepts legacy forms browsers resolve: "2130706433", "0x7f.1", "127.1"
        return ipaddress.IPv4Address(socket.inet_aton(host))
    except OSError:
        return None


def validate_target_url(url: str) -> str:
    """Basic SSRF / open-redirect hygiene for destination URLs.

    shortcut: no DNS resolution, so a public hostname that resolves to a private IP
    (DNS rebinding) passes; resolve + pin the IP if the server ever fetches these URLs.
    """
    url = url.strip()
    if len(url) > MAX_URL_LENGTH:
        raise ValueError(f"URL must be at most {MAX_URL_LENGTH} characters")
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("Only http and https URLs are allowed")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise ValueError("URL must include a host")
    if parts.username or parts.password:
        raise ValueError("URLs with embedded credentials are not allowed")
    if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
        raise ValueError("Local or internal hosts are not allowed")
    ip = _parse_ip(host)
    if ip is not None:
        mapped = getattr(ip, "ipv4_mapped", None)
        if not (mapped or ip).is_global:
            raise ValueError("Private, loopback or reserved IP addresses are not allowed")
    elif "." not in host:
        raise ValueError("URL host must be a fully qualified domain name")
    return url
