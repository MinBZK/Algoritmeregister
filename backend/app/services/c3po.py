from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor

import httpx
from fastapi import HTTPException
from starlette import status

from app.core.settings import Settings
from app.infrastructure import mail as mailing
from app.infrastructure.linkcheck import check_links, find_links, site_base_url
from app.schemas import c3po as c3po_schemas
from app.utils.html import strip_html
from app.utils.logger import get_logger

logger = get_logger(__name__)
env_settings = Settings()

_BROKEN_LINKS = "BROKEN_LINKS"
_LANGUAGE_CHECK_RULE_CODES = [
    "B1_LANGUAGE_LEVEL",
    "LIMITED_SENTENCE_LENGTH",
]
_FORM_MAX_LINKS = 25
_FORM_LINK_BUDGET = 15

_NOT_AVAILABLE = "Niet beschikbaar"


def handle_c3po_exception(
    error: Exception,
    rule_codes: str | list[str] = "",
    organisation_name: str = "",
    algorithm_name: str = "",
) -> None:
    """
    Generate an informative error message.

    Distinct messages are returned for service related exceptions and unknown exceptions.

    :raises HTTPException: If the connection with the C3PO API fails
    """
    if not (env_settings.send_emails and env_settings.notify_c3po_errors):
        logger.info(
            "Notification of C3PO errors is disabled in this environment, email sending aborted."
        )
        return

    if not rule_codes:
        rule_codes_text = _NOT_AVAILABLE
    elif isinstance(rule_codes, list):
        rule_codes_text = ", ".join(rule_codes)
    elif isinstance(rule_codes, str):
        rule_codes_text = rule_codes
    else:
        raise TypeError("Invalid type for rule_codes")

    organisation_name_text = organisation_name or _NOT_AVAILABLE
    algorithm_name_text = algorithm_name or _NOT_AVAILABLE

    prefix = "Dit is een automatisch gegenereerd bericht."
    feedback_message = (
        f"Tijdens het gebruik van de C3PO service in het Algoritmeregister"
        f" is een fout opgetreden van het type '{type(error).__name__}'."
    )
    error_message = str(error)
    postfix = "Bekijk de logging voor meer informatie."

    plain_text_message = (
        f"{prefix}\r\n"
        f"{feedback_message}\r\n"
        f"{postfix}\r\n"
        f"Organisatienaam: {organisation_name_text}.\r\n"
        f"Algoritmenaam: {algorithm_name_text}.\r\n"
        f"Regelcode(s): {rule_codes_text}.\r\n"
    )

    html_message = f"""
        <html>
            <body>
                <p>{prefix}</p>
                <p>{feedback_message}</p>
                <p>
                    <h4>Details foutmelding</b>
                    <h5>Naam algoritme</h5>
                    <p>{algorithm_name_text}<p>
                    <h5>Naam organisatie</h5>
                    <p>{organisation_name_text}<p>
                    <h5>Regelcode(s)</h5>
                    <p>{rule_codes_text}<p>
                    <h5>Technische foutmelding</h5>
                    <code>{error_message}</code>
                </p>
                <p>{postfix}</p>
            </body>
        </html>
    """
    mailing.send_notification_mail(
        receivers=[env_settings.default_receiver_email],
        sender=env_settings.application_mail_address,
        subject="Fout in connectie met C3PO API",
        plain_message=plain_text_message,
        html_message=html_message,
    )


def fetch_c3po_results(body: c3po_schemas.C3poRequest) -> c3po_schemas.C3poResults:
    links = find_links(body.text, site_base_url())[:_FORM_MAX_LINKS]
    with ThreadPoolExecutor(max_workers=1) as pool:
        broken = pool.submit(check_links, links, budget=_FORM_LINK_BUDGET)
        language_rules = _fetch_language_rules(body.text)
        link_rule = broken_links_rule(links, broken.result())
    return c3po_schemas.C3poResults(rules=[*language_rules, link_rule])


def _fetch_language_rules(text: str) -> list[c3po_schemas.RuleResults]:
    data = c3po_schemas.ProcessingRequestOut(
        payload=strip_html(text),
        org_code="algoritmeregister",
        project_code="algreg",
        # C3PO ignores this and runs every rule that is active for the project
        rule_codes=_LANGUAGE_CHECK_RULE_CODES,
    )
    try:
        response = post_c3po_request(data)
    except (HTTPException, httpx.HTTPError) as error:
        logger.warning("Language checks unavailable: %s", error)
        return []
    rules = c3po_schemas.C3poResults(rules=response.json()).rules
    return [rule for rule in rules if rule.rule_code != _BROKEN_LINKS]


def broken_links_rule(
    links: list[str], broken: Mapping[str, int | None]
) -> c3po_schemas.RuleResults:
    failed = [url for url in links if url in broken]
    if not failed:
        message = f"{len(links)} link(s) gevonden. Er zijn geen foutmeldingen."
    elif len(failed) == 1:
        message = f"Er is 1 link gevonden met een foutmelding: {failed[0]}"
    else:
        message = (
            f"Er zijn in totaal {len(links)} links gevonden. {len(failed)} daarvan geven "
            f"een foutmelding: {', '.join(failed)}."
        )
    result: list[object] = [[url, broken[url]] for url in failed]
    return c3po_schemas.RuleResults(
        rule_code=_BROKEN_LINKS,
        title="Gebroken links",
        feedback_message=message,
        passed=not failed,
        result=result,
        severity_level="error",
    )


def post_c3po_request(data: c3po_schemas.ProcessingRequestOut) -> httpx.Response:
    with httpx.Client() as client:
        try:
            post_response = client.post(
                f"{env_settings.c3po_url}/processing-request/batch",
                json=data,
                timeout=45,
            )

            if post_response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_424_FAILED_DEPENDENCY,
                    detail=f"C3PO_REQUEST_FAILED: {post_response.status_code}",
                )
            return post_response
        except (httpx.ConnectError, httpx.HTTPStatusError) as e:
            handle_c3po_exception(
                e,
                rule_codes=(
                    "Niet beschikbaar, regels zijn uitgevoerd in bulk. "
                    "Zie Expert Service logging voor meer info."
                ),
            )
            raise HTTPException(
                status_code=status.HTTP_424_FAILED_DEPENDENCY,
                detail="EXPERT_SERVICE_CONN_ERROR",
            )
