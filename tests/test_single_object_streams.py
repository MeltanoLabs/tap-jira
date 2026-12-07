"""Tests for streams whose endpoint returns a single object."""

from __future__ import annotations

import io
import json
from typing import TYPE_CHECKING

import pytest
import requests

from tap_jira.streams import (
    FilterDefaultShareScopeStream,
    PermissionStream,
    ServerInfoStream,
)
from tap_jira.tap import TapJira

if TYPE_CHECKING:
    from tap_jira.client import JiraStartAtPaginatedStream


@pytest.mark.parametrize(
    ("stream_class", "body"),
    [
        pytest.param(
            FilterDefaultShareScopeStream,
            {"scope": "GLOBAL"},
            id="filter_default_share_scopes",
        ),
        pytest.param(
            PermissionStream,
            {"permissions": {"ADD_COMMENTS": {"key": "ADD_COMMENTS"}}},
            id="permissions",
        ),
        pytest.param(
            ServerInfoStream,
            {"baseUrl": "https://test.atlassian.net", "version": "1001.0.0"},
            id="server_info",
        ),
    ],
)
def test_single_object_response_is_one_record(
    stream_class: type[JiraStartAtPaginatedStream],
    body: dict[str, object],
) -> None:
    tap = TapJira(
        config={
            "domain": "test.atlassian.net",
            "email": "test@example.com",
            "api_token": "test-token",
        },
    )
    response = requests.Response()
    response.raw = io.BytesIO(json.dumps(body).encode())

    records = list(stream_class(tap).parse_response(response))

    assert records == [body]
