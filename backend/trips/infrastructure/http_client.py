"""One GET that returns JSON, with a single retry and no secrets in errors or logs."""

import logging
import re
import time
from typing import Any

import httpx

from trips.application.ports import ProviderUnavailable

ATTEMPTS = 2
RETRY_DELAY_S = 0.3
RETRY_STATUSES = frozenset({502, 503, 504})
_sleep = time.sleep


class ProviderResponseError(Exception):
    """An error status, for the adapter to translate. The message omits the body and URL."""

    def __init__(self, status: int, body: Any) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status
        self.body = body


class _RedactKey(logging.Filter):
    # httpx logs every request URL at INFO, and TomTom takes the key in the query string.
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = re.sub(r"([?&]key=)[^&\s\"]+", r"\1***", record.getMessage())
        record.args = ()
        return True


logging.getLogger("httpx").addFilter(_RedactKey())


def get_json(client: httpx.Client, url: str, params: Any, provider: str) -> Any:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = client.get(url, params=params)
        except httpx.TransportError:
            if attempt == ATTEMPTS:
                # httpx error text can carry the URL, and with it the key.
                raise ProviderUnavailable(provider, "connection failed") from None
        except (httpx.HTTPError, httpx.InvalidURL):
            raise ProviderUnavailable(provider, "request failed") from None
        else:
            if response.status_code not in RETRY_STATUSES or attempt == ATTEMPTS:
                break
        _sleep(RETRY_DELAY_S)

    try:
        body = response.json()
    except ValueError:
        if response.status_code < 400:
            raise ProviderUnavailable(provider, "invalid response") from None
        body = None
    if response.status_code >= 400:
        raise ProviderResponseError(response.status_code, body)
    return body
