"""Unit tests for `scripts/schwab_get_refresh_token.py` error reporting.

Regression: Schwab returns its token-exchange error body gzip-compressed; the
script tried to `.decode()` it, crashed with UnicodeDecodeError (byte 0x8b) and
hid the real reason. No network is used.
"""
from __future__ import annotations

import gzip
import io
import sys
from pathlib import Path
from urllib.error import HTTPError

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import schwab_get_refresh_token as cli  # noqa: E402


def _err(body: bytes, code: int = 400) -> HTTPError:
    return HTTPError("https://api.schwabapi.com/v1/oauth/token", code, "Bad Request", {}, io.BytesIO(body))


def test_gzip_error_body_is_decompressed():
    body = b'{"error":"invalid_grant","error_description":"Bad authorization code"}'
    assert cli.http_error_text(_err(gzip.compress(body))) == body.decode()


def test_plain_error_body_is_returned_as_is():
    assert cli.http_error_text(_err(b'{"error":"x"}')) == '{"error":"x"}'


def test_undecodable_bytes_never_raise():
    out = cli.http_error_text(_err(b"\x8b\xff\xfe not gzip"))
    assert isinstance(out, str) and "not gzip" in out


def test_corrupt_gzip_falls_back_to_the_raw_bytes():
    out = cli.http_error_text(_err(b"\x1f\x8b" + b"garbage"))
    assert isinstance(out, str)


def test_unreadable_body_is_reported_not_raised():
    class Boom(HTTPError):
        def read(self, *a, **k):  # noqa: D401
            raise OSError("socket closed")

    e = Boom("u", 500, "x", {}, io.BytesIO(b""))
    assert "could not read the error body" in cli.http_error_text(e)


def test_token_request_asks_for_an_uncompressed_body(monkeypatch):
    seen = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"refresh_token":"r","access_token":"a"}'

    def fake_urlopen(req, timeout=None):
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        return FakeResp()

    monkeypatch.setattr(cli, "urlopen", fake_urlopen)
    assert cli.exchange_code_for_tokens("code")["refresh_token"] == "r"
    assert seen["headers"]["accept-encoding"] == "identity"
