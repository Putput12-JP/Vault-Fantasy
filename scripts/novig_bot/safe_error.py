"""Short, safe text for an exception the Novig bot stores or serves.

Raw exception text can carry request URLs, headers, signatures or keys. safe_error keeps the exception type and a short reason,
with URLs, header and credential values, long token-like strings and line breaks removed, capped at LIMIT characters."""
import re

LIMIT = 120
_CODE = re.compile(r'^[A-Za-z][A-Za-z0-9_]{2,40}$')

_URL = re.compile(r'\b[a-z][a-z0-9+.-]*://\S+', re.I)
_SECRET = re.compile(
    r'(?i)\b(authorization|proxy-authorization|signature|sig|token|secret|api[-_ ]?key|key[-_ ]?id|private[-_ ]?key|password|passwd|cookie|x-novig-[a-z-]+)'
    r'("?\s*[:=]\s*|\s+)("[^"]*"|\'[^\']*\'|\S+(?:\s+\S+)?)')
_BEARER = re.compile(r'(?i)\b(basic|bearer)\s+\S+')
_LONG = re.compile(r'[A-Za-z0-9+/=_-]{24,}')
_HEX = re.compile(r'\b(?:0x)?[0-9a-fA-F]{16,}\b')


def safe_text(text, limit=LIMIT):
    s = str(text)
    s = _URL.sub('[url]', s)
    s = _BEARER.sub(lambda m: m.group(1) + ' [redacted]', s)
    s = _SECRET.sub(lambda m: m.group(1) + '=[redacted]', s)
    s = _HEX.sub('[redacted]', s)
    s = _LONG.sub('[redacted]', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) <= limit else s[:limit - 3].rstrip() + '...'


def safe_error(e, limit=LIMIT):
    """'TypeName: short safe reason' (or just the type when there is no message)."""
    name = type(e).__name__
    reason = getattr(e, 'reason', None)
    if isinstance(reason, str) and _CODE.match(reason):       # a checked public code (RESTRICTED_NETWORK_REGION), not a secret: never redact it
        return '%s: %s' % (name, reason)
    msg = safe_text(e, limit)
    out = '%s: %s' % (name, msg) if msg else name
    return out if len(out) <= limit else out[:limit - 3].rstrip() + '...'
