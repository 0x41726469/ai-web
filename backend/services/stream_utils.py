"""Stream chunk utilities: pemisah <think>...</think> dan klasifikasi error HTTP/LLM."""

import asyncio
import litellm
import openai


class ThinkTagStreamSplitter:
    """Pisahkan blok <think>...</think> dari content stream secara stateful (aman lintas-chunk)."""

    _OPEN = "<think>"
    _CLOSE = "</think>"

    def __init__(self):
        self._buf = ""
        self._in_think = False

    def feed(self, delta: str) -> list[tuple[str, str]]:
        self._buf += delta
        out: list[tuple[str, str]] = []
        while self._buf:
            tag = self._CLOSE if self._in_think else self._OPEN
            lower = self._buf.lower()
            idx = lower.find(tag)
            if idx != -1:
                before = self._buf[:idx]
                if before:
                    out.append(("reasoning" if self._in_think else "content", before))
                self._buf = self._buf[idx + len(tag):]
                self._in_think = not self._in_think
                continue

            # Simpan kemungkinan prefix tag yang terpotong di akhir chunk
            keep = 0
            max_prefix = min(len(tag) - 1, len(self._buf))
            for k in range(max_prefix, 0, -1):
                if lower.endswith(tag[:k]):
                    keep = k
                    break
            emit_len = len(self._buf) - keep
            if emit_len > 0:
                chunk = self._buf[:emit_len]
                self._buf = self._buf[emit_len:]
                out.append(("reasoning" if self._in_think else "content", chunk))
            break
        return out

    def flush(self) -> list[tuple[str, str]]:
        if not self._buf:
            return []
        rem = self._buf
        self._buf = ""
        return [("reasoning" if self._in_think else "content", rem)]


def _is_auth_error(exc: Exception) -> bool:
    return isinstance(
        exc,
        (
            openai.AuthenticationError,
            openai.PermissionDeniedError,
            litellm.AuthenticationError,
            litellm.PermissionDeniedError,
        ),
    ) or getattr(exc, "status_code", None) in (401, 403)


def _is_bad_request_error(exc: Exception) -> bool:
    return isinstance(
        exc, (openai.BadRequestError, litellm.BadRequestError)
    ) or getattr(exc, "status_code", None) == 400


def _is_rate_limit_or_timeout(exc: Exception) -> bool:
    return (
        isinstance(
            exc,
            (
                openai.RateLimitError,
                openai.APITimeoutError,
                litellm.RateLimitError,
                litellm.Timeout,
                asyncio.TimeoutError,
                TimeoutError,
            ),
        )
        or getattr(exc, "status_code", None) in (408, 429)
        or "429" in str(exc)
        or "timeout" in str(exc).lower()
    )


def _format_single_error_reason(exc: Exception) -> str:
    if (
        isinstance(exc, (openai.APITimeoutError, litellm.Timeout, asyncio.TimeoutError, TimeoutError))
        or "timeout" in str(exc).lower()
    ):
        return "timeout"
    if isinstance(exc, (openai.RateLimitError, litellm.RateLimitError)):
        return "429"
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return str(status_code)
    return type(exc).__name__
