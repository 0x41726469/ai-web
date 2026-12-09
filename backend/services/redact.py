"""Redaksi dan de-redaksi data sensitif (IPv4/IPv6, MAC, hostname internal, secret, kata kunci klien)."""

from dataclasses import dataclass, field
import re

from services.config import SENSITIVE_KEYWORDS_EXTRA


@dataclass
class RedactionState:
    """Menyimpan pemetaan dua arah nilai asli <-> placeholder agar konsisten lintas prompt & jawaban."""

    value_to_placeholder: dict[str, str] = field(default_factory=dict)
    placeholder_to_value: dict[str, str] = field(default_factory=dict)
    counters: dict[str, int] = field(default_factory=dict)

    def placeholder_for(self, category: str, original: str) -> str:
        existing = self.value_to_placeholder.get(original)
        if existing is not None:
            return existing
        next_idx = self.counters.get(category, 0) + 1
        self.counters[category] = next_idx
        placeholder = f"[{category}-{next_idx}]"
        self.value_to_placeholder[original] = placeholder
        self.placeholder_to_value[placeholder] = original
        return placeholder


_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.IGNORECASE,
)

_SECRET_KEY_NAMES = (
    r"(?:password|passwd|pwd|secret(?:[_-]?key)?|client_secret|community|"
    r"api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|"
    r"private[_-]?key|preshared[_-]?key|wpa2[_-]?pre[_-]?shared[_-]?key|"
    r"encrypted[_-]?password|token)"
)
_PREFIXED_SECRET_KEY = rf"(?:[A-Za-z0-9_-]{{0,32}}?{_SECRET_KEY_NAMES})(?![A-Za-z0-9_])"

_BEARER_RE = re.compile(
    r"(?i)\b(authorization\s*[:=]\s*bearer\s+|bearer\s+)([A-Za-z0-9._\-+/=]{8,})"
)
_URL_CRED_RE = re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^:\s/@]*:)([^@\s/]+)(@)")
_QUOTED_D_SECRET_RE = re.compile(
    rf'(?i)(?<![A-Za-z0-9_])(["\']?{_PREFIXED_SECRET_KEY}["\']?(?:\s*[:=]\s*|\s+))"([^"\r\n]+)"'
)
_QUOTED_S_SECRET_RE = re.compile(
    rf"(?i)(?<![A-Za-z0-9_])([\"']?{_PREFIXED_SECRET_KEY}[\"']?(?:\s*[:=]\s*|\s+))'([^'\r\n]+)'"
)
_UNQUOTED_SECRET_RE = re.compile(
    rf"(?i)(?<![A-Za-z0-9_])({_PREFIXED_SECRET_KEY}\s*[:=]\s*)([^\s,;\]\}}'\"#]+)"
)

_SPACE_SECRET_RE = re.compile(                      # <-- tambahan
    r"(?i)(?<![A-Za-z0-9_])((?:snmp[\s-]*)?(?:community|password|passwd|pwd|secret|token)"
    r"(?:\s+(?:string|is|adalah|nya|=))*\s+)"
    r"([^\s,;\"']*[\d!@#$%^&*][^\s,;\"']*?)(?=\.?(?:\s|$))"
)

_MIKROTIK_SNMP_RE = re.compile(
    r'(?i)(/snmp\s+community\s+add\b[^\r\n]*?\bname=)("[^"\r\n]+"|\'[^\'\r\n]+\'|[^\s,;]+)'
)
_ENABLE_SECRET_RE = re.compile(
    r"(?i)(\benable\s+(?:secret|password)\s+(?:[0-9]\s+)?)([^\s\r\n]+)"
)
_USERNAME_SECRET_RE = re.compile(
    r"(?i)(\busername\s+\S+(?:\s+privilege\s+\d+)?\s+(?:password|secret)\s+(?:[0-9]\s+)?)([^\s\r\n]+)"
)
_SNMP_COMMUNITY_RE = re.compile(r"(?i)(\bsnmp-server\s+community\s+)([^\s\r\n]+)")
_KEY_STRING_RE = re.compile(r"(?i)(\bkey-string\s+(?:[0-9]\s+)?)([^\s\r\n]+)")
_ENCRYPTED_PASSWORD_RE = re.compile(
    r"(?i)(\bencrypted-password\s+)([^\s;\"'\r\n]+)"
)
_RAW_TOKENS_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|AKIA[0-9A-Z]{12,}|gh[pousr]_[A-Za-z0-9_]{12,})\b"
)

_MAC_COLON_RE = re.compile(
    r"(?<![0-9A-Fa-f:-])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])"
)
_MAC_DOT_RE = re.compile(
    r"(?<![0-9A-Fa-f.])(?:[0-9A-Fa-f]{4}\.){2}[0-9A-Fa-f]{4}(?![0-9A-Fa-f.])"
)
_IPV6_RE = re.compile(
    r"(?<![0-9A-Za-z:])(?:"
    r"(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}|"
    r"(?:[0-9A-Fa-f]{1,4}:){1,7}:|"
    r"(?:[0-9A-Fa-f]{1,4}:){1,6}:[0-9A-Fa-f]{1,4}|"
    r"(?:[0-9A-Fa-f]{1,4}:){1,5}(?::[0-9A-Fa-f]{1,4}){1,2}|"
    r"(?:[0-9A-Fa-f]{1,4}:){1,4}(?::[0-9A-Fa-f]{1,4}){1,3}|"
    r"(?:[0-9A-Fa-f]{1,4}:){1,3}(?::[0-9A-Fa-f]{1,4}){1,4}|"
    r"(?:[0-9A-Fa-f]{1,4}:){1,2}(?::[0-9A-Fa-f]{1,4}){1,5}|"
    r"[0-9A-Fa-f]{1,4}:(?::[0-9A-Fa-f]{1,4}){1,6}|"
    r"::(?:[0-9A-Fa-f]{1,4}:){0,5}[0-9A-Fa-f]{1,4}|"
    r"::"
    r")(?:/\d{1,3})?(?![0-9A-Za-z:])"
)
_IPV4_RE = re.compile(
    r"(?<![\d])(?<!\d\.)(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
    r"(?:\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}(?!\d)(?!\.\d)"
)
_INTERNAL_FQDN_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"
    r"\.(?:local|internal|lan|corp|home|arpa|intranet|localdomain|intra|mgmt|noc)"
    r"(?![A-Za-z0-9_-])(?!\.[A-Za-z0-9])",
    re.IGNORECASE,
)
_DEVICE_HOSTNAME_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:rtr|sw|fw|gw)-[\w-]*\d[\w-]*(?![A-Za-z0-9_-])",
    re.IGNORECASE,
)


def _sub_group(
    pattern: re.Pattern[str],
    text: str,
    state: RedactionState,
    category: str,
    secret_group: int,
    prefix_group: int | None = None,
    suffix_group: int | None = None,
    quote: str = "",
) -> str:
    def _repl(m: re.Match[str]) -> str:
        raw_val = m.group(secret_group)
        if raw_val.startswith(f"[{category}-") and raw_val.endswith("]"):
            return m.group(0)
        placeholder = state.placeholder_for(category, raw_val)
        prefix = m.group(prefix_group) if prefix_group is not None else ""
        suffix = m.group(suffix_group) if suffix_group is not None else ""
        return f"{prefix}{quote}{placeholder}{quote}{suffix}"

    return pattern.sub(_repl, text)


def redact_sensitif(
    text: str,
    extra_keywords: list[str] | None = None,
    state: RedactionState | None = None,
) -> str:
    """
    Samarkan IPv4/IPv6, MAC address, hostname/FQDN internal, secret/API key, dan kata kunci klien
    memakai placeholder konsisten ([IP-1], [HOST-2], [MAC-1], [SECRET-1], [SITE-1], ...).
    """
    if not text:
        return text

    ctx = state if state is not None else RedactionState()
    out = text

    # 1. Private keys & secrets berpola jelas
    out = _PRIVATE_KEY_RE.sub(
        lambda m: ctx.placeholder_for("SECRET", m.group(0)), out
    )
    out = _sub_group(_BEARER_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(
        _URL_CRED_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1, suffix_group=3
    )
    out = _sub_group(
        _QUOTED_D_SECRET_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1, quote='"'
    )
    out = _sub_group(
        _QUOTED_S_SECRET_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1, quote="'"
    )
    out = _sub_group(_UNQUOTED_SECRET_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(_SPACE_SECRET_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(_MIKROTIK_SNMP_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(_ENABLE_SECRET_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(_USERNAME_SECRET_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(_SNMP_COMMUNITY_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(_KEY_STRING_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _sub_group(_ENCRYPTED_PASSWORD_RE, out, ctx, "SECRET", secret_group=2, prefix_group=1)
    out = _RAW_TOKENS_RE.sub(
        lambda m: ctx.placeholder_for("SECRET", m.group(0)), out
    )

    # 2. MAC address, IPv6, IPv4
    out = _MAC_COLON_RE.sub(lambda m: ctx.placeholder_for("MAC", m.group(0)), out)
    out = _MAC_DOT_RE.sub(lambda m: ctx.placeholder_for("MAC", m.group(0)), out)
    out = _IPV6_RE.sub(lambda m: ctx.placeholder_for("IPV6", m.group(0)), out)
    out = _IPV4_RE.sub(lambda m: ctx.placeholder_for("IP", m.group(0)), out)

    # 3. Internal FQDN & device hostname (wajib berdigit pada prefiks rtr|sw|fw|gw)
    out = _INTERNAL_FQDN_RE.sub(lambda m: ctx.placeholder_for("HOST", m.group(0)), out)
    out = _DEVICE_HOSTNAME_RE.sub(lambda m: ctx.placeholder_for("HOST", m.group(0)), out)

    # 4. Kata kunci tambahan (nama klien / site)
    keywords = extra_keywords if extra_keywords is not None else SENSITIVE_KEYWORDS_EXTRA
    clean_keywords = sorted(
        {kw.strip() for kw in keywords if kw and kw.strip()},
        key=len,
        reverse=True,
    )
    if clean_keywords:
        kw_pattern = re.compile(
            r"(?<![A-Za-z0-9_])(?:"
            + "|".join(re.escape(kw) for kw in clean_keywords)
            + r")(?![A-Za-z0-9_])",
            re.IGNORECASE,
        )
        out = kw_pattern.sub(lambda m: ctx.placeholder_for("SITE", m.group(0)), out)

    return out


def deredact_sensitif(text: str, state: RedactionState | None) -> str:
    """Kembalikan placeholder ([IP-1], [HOST-2], ...) di output teks ke nilai aslinya."""
    if not text or state is None or not state.placeholder_to_value:
        return text
    placeholders = sorted(state.placeholder_to_value.keys(), key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(ph) for ph in placeholders))
    return pattern.sub(lambda m: state.placeholder_to_value[m.group(0)], text)
