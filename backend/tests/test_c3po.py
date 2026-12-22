"""Coverage for app.services.c3po.

Covers:
  - handle_c3po_exception: short-circuit, rule_codes shaping, mail dispatch
  - fetch_c3po_results: orchestration + strip_html
  - post_c3po_request: 200 happy path, non-200 → 424, connect error → 424 + mail
"""

from typing import ClassVar
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException

# Pre-import schemas to break the cloud_translators → c3po → schemas cycle
from app import schemas  # noqa: F401
from app.schemas.c3po.request_out import ProcessingRequestOut
from app.services import c3po as c3po_module
from app.services.c3po import (
    fetch_c3po_results,
    handle_c3po_exception,
    post_c3po_request,
)

# ---------- handle_c3po_exception --------------------------------------------


class TestHandleC3poException:
    def test_short_circuits_when_emails_disabled(self, mocker):
        # If send_emails is off, the function must return without touching mailing
        mocker.patch.object(c3po_module.env_settings, "send_emails", False)
        mail_mock = mocker.patch.object(c3po_module.mailing, "send_notification_mail")

        handle_c3po_exception(RuntimeError("oops"), rule_codes="X")
        mail_mock.assert_not_called()

    def test_short_circuits_when_notify_c3po_errors_disabled(self, mocker):
        mocker.patch.object(c3po_module.env_settings, "send_emails", True)
        mocker.patch.object(c3po_module.env_settings, "notify_c3po_errors", False)
        mail_mock = mocker.patch.object(c3po_module.mailing, "send_notification_mail")

        handle_c3po_exception(RuntimeError("oops"))
        mail_mock.assert_not_called()

    def test_sends_mail_with_string_rule_codes(self, mocker):
        mocker.patch.object(c3po_module.env_settings, "send_emails", True)
        mocker.patch.object(c3po_module.env_settings, "notify_c3po_errors", True)
        mail_mock = mocker.patch.object(c3po_module.mailing, "send_notification_mail")

        handle_c3po_exception(
            RuntimeError("boom"),
            rule_codes="BROKEN_LINKS",
            organisation_name="ICTU",
            algorithm_name="Algo X",
        )
        assert mail_mock.call_count == 1
        kwargs = mail_mock.call_args.kwargs
        assert "BROKEN_LINKS" in kwargs["plain_message"]
        assert "ICTU" in kwargs["plain_message"]
        assert "Algo X" in kwargs["plain_message"]
        # Subject reflects the fault domain
        assert "C3PO" in kwargs["subject"]

    def test_joins_list_rule_codes(self, mocker):
        mocker.patch.object(c3po_module.env_settings, "send_emails", True)
        mocker.patch.object(c3po_module.env_settings, "notify_c3po_errors", True)
        mail_mock = mocker.patch.object(c3po_module.mailing, "send_notification_mail")

        handle_c3po_exception(RuntimeError("boom"), rule_codes=["A", "B", "C"])
        body = mail_mock.call_args.kwargs["plain_message"]
        assert "A, B, C" in body

    def test_falls_back_to_niet_beschikbaar_when_missing(self, mocker):
        # Empty / falsy fields must surface as the Dutch "Not available" placeholder
        mocker.patch.object(c3po_module.env_settings, "send_emails", True)
        mocker.patch.object(c3po_module.env_settings, "notify_c3po_errors", True)
        mail_mock = mocker.patch.object(c3po_module.mailing, "send_notification_mail")

        handle_c3po_exception(RuntimeError("boom"))
        body = mail_mock.call_args.kwargs["plain_message"]
        assert "Niet beschikbaar" in body


# ---------- post_c3po_request -------------------------------------------------


def _ok_response(json_body=None):
    r = MagicMock(spec=httpx.Response)
    r.status_code = 200
    r.json.return_value = json_body if json_body is not None else []
    return r


class TestPostC3poRequest:
    def test_returns_response_on_200(self, mocker):
        client = MagicMock()
        client.__enter__.return_value = client
        client.post.return_value = _ok_response()
        mocker.patch.object(c3po_module.httpx, "Client", return_value=client)

        data: ProcessingRequestOut = {
            "payload": "x",
            "rule_codes": ["A"],
            "org_code": "ictu",
            "project_code": "algreg",
        }
        response = post_c3po_request(data)
        assert response.status_code == 200

    def test_non_200_translates_to_424(self, mocker):
        bad = MagicMock(spec=httpx.Response)
        bad.status_code = 500
        client = MagicMock()
        client.__enter__.return_value = client
        client.post.return_value = bad
        mocker.patch.object(c3po_module.httpx, "Client", return_value=client)

        data: ProcessingRequestOut = {
            "payload": "x",
            "rule_codes": [],
            "org_code": "ictu",
            "project_code": "algreg",
        }
        with pytest.raises(HTTPException) as ei:
            post_c3po_request(data)
        assert ei.value.status_code == 424
        assert "500" in str(ei.value.detail)  # status leaks into detail for debugging

    def test_connect_error_dispatches_mail_and_raises_424(self, mocker):
        client = MagicMock()
        client.__enter__.return_value = client
        client.post.side_effect = httpx.ConnectError("unreachable")
        mocker.patch.object(c3po_module.httpx, "Client", return_value=client)
        # Stub mailing so the 424 path doesn't try to send a real email
        mail_mock = mocker.patch.object(c3po_module, "handle_c3po_exception")

        data: ProcessingRequestOut = {
            "payload": "x",
            "rule_codes": [],
            "org_code": "ictu",
            "project_code": "algreg",
        }
        with pytest.raises(HTTPException) as ei:
            post_c3po_request(data)
        assert ei.value.status_code == 424
        assert ei.value.detail == "EXPERT_SERVICE_CONN_ERROR"
        # The error handler was invoked so an operator gets notified
        assert mail_mock.call_count == 1


# ---------- fetch_c3po_results -----------------------------------------------


class TestFetchC3poResults:
    def test_strips_html_before_dispatching(self, mocker):
        # Verify the body's HTML is stripped before being sent to C3PO. We
        # return an empty rule list — exercising the schema shape isn't the
        # point; the strip_html behaviour on the outgoing payload is.
        post_mock = mocker.patch.object(
            c3po_module, "post_c3po_request", return_value=_ok_response([])
        )

        body = c3po_module.c3po_schemas.C3poRequest(text="<p>hello <b>world</b></p>")
        result = fetch_c3po_results(body)
        sent = post_mock.call_args.args[0]
        # Payload is plain text — no tags
        assert "<p>" not in sent["payload"]
        assert "hello" in sent["payload"]
        assert [rule.rule_code for rule in result.rules] == ["BROKEN_LINKS"]
        assert result.rules[0].passed is True

    @staticmethod
    def _rule(rule_code: str) -> dict:
        return {
            "rule_code": rule_code,
            "title": rule_code,
            "feedback_message": "",
            "passed": False,
            "result": None,
            "severity_level": "warning",
        }

    def test_c3po_broken_links_is_replaced_by_the_internal_check(self, mocker):
        mocker.patch.object(
            c3po_module,
            "post_c3po_request",
            return_value=_ok_response(
                [self._rule("B1_LANGUAGE_LEVEL"), self._rule("BROKEN_LINKS")]
            ),
        )
        check = mocker.patch.object(
            c3po_module, "check_links", return_value={"https://dood.example/x": 404}
        )

        body = c3po_module.c3po_schemas.C3poRequest(
            text='<p>Zie <a href="https://dood.example/x">lees meer</a></p>'
        )
        result = fetch_c3po_results(body)

        assert check.call_args.args[0] == ["https://dood.example/x"]
        assert [rule.rule_code for rule in result.rules] == ["B1_LANGUAGE_LEVEL", "BROKEN_LINKS"]
        link_rule = result.rules[1]
        assert link_rule.passed is False
        assert link_rule.title == "Gebroken links"
        assert link_rule.severity_level == "error"
        assert link_rule.result == [["https://dood.example/x", 404]]

    def test_links_are_still_checked_when_c3po_is_down(self, mocker):
        mocker.patch.object(
            c3po_module,
            "post_c3po_request",
            side_effect=HTTPException(status_code=424, detail="EXPERT_SERVICE_CONN_ERROR"),
        )
        mocker.patch.object(c3po_module, "check_links", return_value={"https://dood.example": None})

        body = c3po_module.c3po_schemas.C3poRequest(text="Zie https://dood.example.")
        result = fetch_c3po_results(body)

        assert [rule.rule_code for rule in result.rules] == ["BROKEN_LINKS"]
        assert result.rules[0].passed is False


class TestBrokenLinksRule:
    LINKS: ClassVar[list[str]] = ["https://a.example", "https://b.example", "https://c.example"]

    def test_message_without_broken_links(self):
        rule = c3po_module.broken_links_rule(self.LINKS, {})

        assert rule.passed is True
        assert rule.feedback_message == "3 link(s) gevonden. Er zijn geen foutmeldingen."

    def test_message_with_one_broken_link(self):
        rule = c3po_module.broken_links_rule(self.LINKS, {"https://b.example": 404})

        assert rule.feedback_message == (
            "Er is 1 link gevonden met een foutmelding: https://b.example"
        )

    def test_message_with_several_broken_links(self):
        rule = c3po_module.broken_links_rule(
            self.LINKS, {"https://a.example": None, "https://c.example": 500}
        )

        assert rule.feedback_message == (
            "Er zijn in totaal 3 links gevonden. 2 daarvan geven een foutmelding: "
            "https://a.example, https://c.example."
        )
        assert rule.result == [["https://a.example", None], ["https://c.example", 500]]
