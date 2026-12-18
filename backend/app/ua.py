import hashlib
import hmac
import re
from urllib.parse import urlsplit

_BOT = re.compile(r"bot|crawl|spider|slurp|facebookexternalhit|preview|curl|wget|python-|httpclient|headless|okhttp", re.I)
_TABLET = re.compile(r"ipad|tablet|kindle|silk|playbook|android(?!.*mobile)", re.I)
_MOBILE = re.compile(r"mobi|iphone|ipod|android|blackberry|opera mini|iemobile", re.I)

# Order matters: Edge/Opera/Samsung UAs also contain "Chrome", Chrome UAs also contain "Safari".
_BROWSERS = (
    ("Edge", re.compile(r"Edg(e|A|iOS)?/")),
    ("Opera", re.compile(r"OPR/|Opera")),
    ("Samsung Internet", re.compile(r"SamsungBrowser")),
    ("Whale", re.compile(r"Whale/")),
    ("Chrome", re.compile(r"Chrome/|CriOS/")),
    ("Firefox", re.compile(r"Firefox/|FxiOS/")),
    ("Safari", re.compile(r"Version/.*Safari/")),
)
_OSES = (
    ("Windows", re.compile(r"Windows NT")),
    ("iOS", re.compile(r"iPhone|iPad|iPod")),
    ("macOS", re.compile(r"Mac OS X|Macintosh")),
    ("Android", re.compile(r"Android")),
    ("ChromeOS", re.compile(r"CrOS")),
    ("Linux", re.compile(r"Linux")),
)


def parse_user_agent(ua: str | None) -> tuple[str, str, str]:
    """Returns (device_type, browser, os)."""
    ua = ua or ""
    if not ua or _BOT.search(ua):
        device = "Bot"
    elif _TABLET.search(ua):
        device = "Tablet"
    elif _MOBILE.search(ua):
        device = "Mobile"
    else:
        device = "Desktop"
    browser = next((name for name, rx in _BROWSERS if rx.search(ua)), "Other")
    os_name = next((name for name, rx in _OSES if rx.search(ua)), "Other")
    return device, browser, os_name


def referrer_domain(referer: str | None) -> str:
    host = urlsplit(referer).hostname if referer else None
    if not host:
        return "Direct"
    return host.removeprefix("www.")


def hash_ip(ip: str, secret: str) -> str:
    # Keyed hash: a plain SHA-256 of an IPv4 address is reversible by brute force (only 2^32 inputs).
    return hmac.new(secret.encode(), ip.encode(), hashlib.sha256).hexdigest()
