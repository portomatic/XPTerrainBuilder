"""``O4_Imagery_Sources.api_key`` / ``set_api_key``: the one imagery-key
store another app reads through (docs/SceneryMapKit.md).  Keys go to the
engine's own secret store (``O4_Authenticated_Sessions``); here a fake
broker stands in for it, so no keyring and no network.
"""
from __future__ import annotations

import os
import sys

import pytest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for _path in (os.path.join(REPO_ROOT, "src"), os.path.join(REPO_ROOT, "Providers")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import O4_Imagery_Sources as SOURCES  # noqa: E402
import O4_Imagery_Utils as IMG  # noqa: E402
import O4_UI_Utils as UI  # noqa: E402


class _Broker:
    def __init__(self):
        self.store = {}

    def request(self, op, session, account, secret=None):
        key = (session, account)
        if op == "get":
            return True, self.store.get(key), ""
        if op == "set":
            self.store[key] = secret
            return True, None, ""
        self.store.pop(key, None)
        return True, None, ""


@pytest.fixture
def broker(monkeypatch):
    fake = _Broker()
    monkeypatch.setattr(UI, "secret_broker", fake, raising=False)
    monkeypatch.setitem(IMG.providers_dict, "KEYED", {
        "code": "KEYED", "session_name": "keyed_service",
        "credential_kind": "api_key"})
    monkeypatch.setitem(IMG.providers_dict, "OPEN", {"code": "OPEN"})
    return fake


def test_round_trip(broker):
    assert SOURCES.api_key("KEYED") is None
    SOURCES.set_api_key("KEYED", "  abc123 ")
    assert SOURCES.api_key("KEYED") == "abc123"
    assert list(broker.store) == [("keyed_service", "api-key")]


def test_blank_forgets(broker):
    SOURCES.set_api_key("KEYED", "abc")
    SOURCES.set_api_key("KEYED", None)
    assert SOURCES.api_key("KEYED") is None
    assert broker.store == {}


def test_same_store_as_a_build(broker):
    """The key a build reads (``ensure_api_key``) is the one set here."""
    import O4_Authenticated_Sessions as SESSIONS
    SOURCES.set_api_key("KEYED", "k-1")
    assert SESSIONS.ensure_api_key(IMG.providers_dict["KEYED"]) == "k-1"


@pytest.mark.parametrize("code", ["OPEN", "NO_SUCH_SOURCE"])
def test_source_without_a_key(broker, code):
    with pytest.raises(ValueError):
        SOURCES.api_key(code)
    with pytest.raises(ValueError):
        SOURCES.set_api_key(code, "x")
