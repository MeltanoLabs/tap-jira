"""REST client handling, including tap-jiraStream base class."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any, TypeVar

import requests.auth
from singer_sdk.streams import RESTStream

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from requests import Response
    from singer_sdk.helpers.types import Context

    _Auth = Callable[[requests.PreparedRequest], requests.PreparedRequest]


_TNextPageToken = TypeVar("_TNextPageToken")


class ResumableAPIError(Exception):
    """Exception raised for resumable API errors."""

    def __init__(self, message: str, response: requests.Response) -> None:
        """Keep the failed response as an attribute."""
        super().__init__(message)
        self.response = response


class JiraStream(RESTStream[_TNextPageToken]):
    """tap-jira stream class."""

    next_page_token_jsonpath = "$.paging.start"  # noqa: S105
    records_jsonpath = "$[*]"  # Or override `parse_response`.
    instance_name: str

    @override
    @property
    def url_base(self) -> str:
        """Returns base url."""
        cloud_id = self.config.get("cloud_id")
        if cloud_id:
            return f"https://api.atlassian.com/ex/jira/{cloud_id}/rest/api/3"
        domain = self.config["domain"]
        return f"https://{domain}/rest/api/3"

    @override
    @property
    def authenticator(self) -> _Auth:
        """Stream authenticator."""
        return requests.auth.HTTPBasicAuth(
            password=self.config["api_token"],
            username=self.config["email"],
        )

    @override
    @property
    def http_headers(self) -> dict[str, str]:
        """Force English-language responses from the Jira Cloud API.

        Without this, error messages (e.g. "The board does not support
        sprints") are localized to the API user's profile language, which
        breaks string-matching in ``validate_response`` overrides.
        See https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/#special-request-headers
        """
        headers: dict[str, str] = super().http_headers
        headers["Accept-Language"] = "en"
        headers["X-Force-Accept-Language"] = "true"
        return headers

    @override
    def get_records(self, context: Context | None) -> Iterable[dict[str, Any]]:
        try:
            yield from super().get_records(context)
        except ResumableAPIError as e:
            self.logger.warning(e)


class JiraStartAtPaginatedStream(JiraStream[int]):
    """Jira stream that uses the startAt pagination parameter."""

    @override
    def get_url_params(
        self,
        context: Context | None,
        next_page_token: int | None,
    ) -> dict[str, Any]:
        """Return a dictionary of values to be used in URL parameterization."""
        params: dict[str, Any] = {}
        if next_page_token:
            params["startAt"] = next_page_token
        if self.replication_key:
            params["sort"] = "asc"
            params["order_by"] = self.replication_key

        return params

    def get_next_page_token(
        self,
        response: Response,
        previous_token: int | None,
    ) -> int | None:
        """Return a token for identifying next page or None if no more pages."""
        # If pagination is required, return a token which can be used to get the
        #       next page. If this is the final page, return "None" to end the
        #       pagination loop.
        resp_json = response.json()

        if previous_token is None:
            previous_token = 0

        total = -1
        results = 0
        _value = None
        is_last = None

        if (
            isinstance(resp_json, dict)
            and resp_json.get(self.instance_name) is not None
        ):
            _value = resp_json.get(self.instance_name)
            total = resp_json.get("total", -1)
            is_last = resp_json.get("isLast")
            results = len(_value)  # type: ignore[arg-type]

        if isinstance(is_last, bool) and total == -1 and not is_last:
            return previous_token + results

        if _value is None:
            page = resp_json
            if len(page) == 0 or total <= previous_token + results:
                return None
        elif len(_value) == 0 or total <= previous_token + results:
            return None

        return previous_token + results
