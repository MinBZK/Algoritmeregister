from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app import models
from app.core.settings import Settings
from app.crud.organisation import OrganisationRepository
from app.infrastructure import mail as mailing
from app.middleware import kc_settings
from app.middleware.middleware import get_db
from app.schemas.action import EmailType
from app.schemas.misc import Language
from app.services.keycloak.repository import KeycloakRepository
from app.utils.logger import get_logger

logger = get_logger(__name__)
env_settings = Settings()

DEFAULT_SENDER = env_settings.application_mail_address
DEFAULT_RECEIVER = env_settings.default_receiver_email
SELFSERVICEFORM_URL = env_settings.selfserviceform_url

LOG_ALGORITHM_NOT_FOUND = "No algorithm found with lars %s. Mail not sent"
LOG_LAST_EDIT_NOT_FOUND = "Last edit of algoritme_version %s not found. Mail not sent"
LOG_ORGANISATION_NOT_FOUND = "No organisation found for lars %s. Mail not sent"


def send_email(
    db: Session,
    email_type: EmailType,
    lars: str | None = None,
) -> None:
    match email_type:
        case EmailType.RETRACT_SELF_PUBLISH_TWO:
            if lars is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="LARS_REQUIRED_FOR_RETRACT_SELF_PUBLISH_TWO",
                )
            handle_retract_self_publish_mail(lars, db)
        case EmailType.PUBLISH_SELF_PUBLISH_TWO:
            if lars is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="LARS_REQUIRED_FOR_PUBLISH_SELF_PUBLISH_TWO",
                )
            handle_publish_self_publish_mail(lars, db)
        case EmailType.RELEASE_ICTU_LAST:
            if lars is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="LARS_REQUIRED_FOR_RELEASE_ICTU_LAST",
                )
            handle_release_mail(lars, db)
        case EmailType.RETRACT:
            if lars is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="LARS_REQUIRED_FOR_RETRACT",
                )
            handle_retract_mail(lars, db)
        case EmailType.RELEASE_SELF_PUBLISH_TWO:
            if lars is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="LARS_REQUIRED_FOR_RELEASE_SELF_PUBLISH_TWO",
                )
            handle_release_self_publish_mail(lars, db)
        case EmailType.REJECT_SELF_PUBLISH_TWO:
            if lars is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="LARS_REQUIRED_FOR_REJECT_SELF_PUBLISH_TWO",
                )
            handle_reject_self_publish_mail(lars, db)
        case _:
            # Without this the two self-publish-two types fell through
            # silently, so the approver was never told a release awaited review
            # and the requester never heard a rejection. Any new unmatched type
            # is now at least logged instead of lost.
            logger.warning("No mail handler for email type %s; no mail sent", email_type)


def get_algoritme_version(db: Session, lars: str) -> models.AlgoritmeVersion | None:
    stmt = (
        select(models.AlgoritmeVersion)
        .join(models.Algoritme)
        .where(
            models.Algoritme.lars == lars,
            models.AlgoritmeVersion.language == Language.NLD,
        )
        .order_by(models.AlgoritmeVersion.create_dt.desc())
        .limit(1)
        .options(
            selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                models.Algoritme.organisation
            )
        )
    )
    result = db.execute(stmt).scalars().first()
    return result


def get_action_history_by_alg_version_id(
    db: Session, alg_version_id: int
) -> models.ActionHistory | None:
    stmt = (
        select(models.ActionHistory)
        .where(models.ActionHistory.algoritme_version_id == alg_version_id)
        .order_by(models.ActionHistory.create_dt.desc())
        .limit(1)
    )
    result = db.execute(stmt).scalars().first()
    return result


def get_timestamp_now() -> str:
    return datetime.now().astimezone(ZoneInfo("Europe/Amsterdam")).strftime("%H:%M")


def handle_release_mail(lars: str, db: Session = Depends(get_db)):
    algoritme_version = get_algoritme_version(db, lars)
    if not algoritme_version:
        logger.error(LOG_ALGORITHM_NOT_FOUND, lars)
        return

    action_history_entry = get_action_history_by_alg_version_id(db, algoritme_version.id)
    if not action_history_entry:
        logger.error(LOG_LAST_EDIT_NOT_FOUND, algoritme_version.id)
        return

    editor_name = action_history_entry.user_id

    previous_publication_count = db.execute(
        text(""" select count(*)
        from action_history h
        inner join algoritme_version v on v.id = h.algoritme_version_id
        inner join algoritme a on a.id = v.algoritme_id
        where
        h.operation = 'published'
        and a.lars = :lars
        ;"""),
        {"lars": algoritme_version.lars},
    )
    if previous_publication_count.scalar() == 0:
        subject = f"Vrijgave voor eerste publicatie: {algoritme_version.name}"
        first_publication_addendum = "<p> Deze beschrijving is nog niet eerder gepubliceerd. </p>"
    else:
        subject = f"Vrijgave voor publicatie: {algoritme_version.name}"
        first_publication_addendum = ""

    webform_link = f"{SELFSERVICEFORM_URL}/algoritme/{algoritme_version.lars}/bewerken"

    time = get_timestamp_now()

    receivers = [DEFAULT_RECEIVER]
    sender = DEFAULT_SENDER

    plain_message = f"""Beste beheerder, Er is een nieuw algoritme vrijgegeven
      van de organisatie {algoritme_version.organization}."""
    html_message = f"""
        <html>
            <body>
                <p>
                    Een nieuwe versie van algoritmebeschrijving {algoritme_version.name} [{algoritme_version.lars}] is
                    door {editor_name} van {algoritme_version.organization},
                    op {datetime.date(datetime.now())} om {time}
                    vrijgegeven voor publicatie.
                </p>
                <p> Gelieve deze beschrijving te reviewen en bij goedkeuring te
                publiceren via <a href="{webform_link}"> deze link </a>. </p>
                <p> Gelieve bij afkeuring contact op te nemen met de algoritmehouder om af te stemmen welke aanpassing
                nodig is. </p>

                {first_publication_addendum}

                <p> Dit is een automatisch bericht. </p>
            </body>
        </html>
        """

    mailing.send_notification_mail(
        receivers=receivers,
        sender=sender,
        subject=subject,
        plain_message=plain_message,
        html_message=html_message,
    )


def handle_retract_mail(lars: str, db: Session = Depends(get_db)):
    algoritme_version = get_algoritme_version(db, lars)
    if not algoritme_version:
        logger.error("Algoritme_version not found. Retract mail not sent.")
        return

    action_history_entry = get_action_history_by_alg_version_id(db, algoritme_version.id)
    if not action_history_entry:
        logger.error("Last edit of algoritme_version not found. Mail not sent.")
        return

    editor_name = action_history_entry.user_id

    time = get_timestamp_now()

    receivers = [DEFAULT_RECEIVER]
    sender = DEFAULT_SENDER
    subject = f"Ingetrokken: {algoritme_version.name}"
    plain_message = f"""Beste beheerder, Er is een algoritme ingetrokken
      van de organisatie {algoritme_version.organization}."""
    html_message = f"""
        <html>
            <body>
                <p>
                    Een algoritmebeschrijving: {algoritme_version.name} [{algoritme_version.lars}] is
                    door {editor_name} van {algoritme_version.organization}, op {datetime.date(datetime.now())} om
                      {time} ingetrokken.
                </p>

                <p> Dit is een automatisch bericht. </p>
            </body>
        </html>
        """

    mailing.send_notification_mail(
        receivers=receivers,
        sender=sender,
        subject=subject,
        plain_message=plain_message,
        html_message=html_message,
    )


def handle_release_self_publish_mail(lars: str, db: Session = Depends(get_db)):
    organisation_repo = OrganisationRepository(db)
    organisation = organisation_repo.get_by_lars(lars)

    if not organisation:
        logger.error(LOG_ORGANISATION_NOT_FOUND, lars)
        return

    kc_repo = KeycloakRepository(kc_settings)
    keycloak_users = kc_repo.get_all(group=organisation.org_id)

    algoritme_version = get_algoritme_version(db, lars)
    if not algoritme_version:
        logger.error(LOG_ALGORITHM_NOT_FOUND, lars)
        return

    action_history_entry = get_action_history_by_alg_version_id(db, algoritme_version.id)
    if not action_history_entry:
        logger.error(LOG_LAST_EDIT_NOT_FOUND, algoritme_version.id)
        return

    editor_name = action_history_entry.user_id

    time = get_timestamp_now()

    kc_receivers = [user.username for user in keycloak_users]
    receivers = [DEFAULT_RECEIVER, *kc_receivers]
    sender = DEFAULT_SENDER
    subject = f"Self-service vrijgave van algoritme: {algoritme_version.name}"
    selfserviceform_link = f"{SELFSERVICEFORM_URL}/algoritme/{algoritme_version.lars}/bewerken"

    plain_message = f"""Beste lezer, Er is een algoritme vrijgegeven
      van de organisatie {algoritme_version.organization}."""
    html_message = f"""
        <html>
            <body>
                <p> Beste lezer, </p>
                <p>
                    Via het Self-serviceformulier van het Algoritmeregister is een vrijgave van algoritme: {algoritme_version.name} uitgevoerd.
                </p>
                <p>
                    De algoritmebeschrijving {algoritme_version.name} [{algoritme_version.lars}] is
                    door {editor_name} van {algoritme_version.organization},
                    op {datetime.date(datetime.now())} om {time}
                    vrijgegeven voor publicatie.
                </p>
                <p> Gelieve deze beschrijving te reviewen en bij goedkeuring te
                publiceren via <a href="{selfserviceform_link}"> deze link </a>. </p>
                <p> Gelieve bij afkeuring contact op te nemen met de algoritmehouder om af te stemmen welke aanpassing
                nodig is. </p>

                <p> Dit is een automatisch bericht. </p>
            </body>
        </html>
        """

    mailing.send_notification_mail(
        receivers=receivers,
        sender=sender,
        subject=subject,
        plain_message=plain_message,
        html_message=html_message,
    )


def handle_reject_self_publish_mail(lars: str, db: Session = Depends(get_db)):
    organisation_repo = OrganisationRepository(db)
    organisation = organisation_repo.get_by_lars(lars)

    if not organisation:
        logger.error(LOG_ORGANISATION_NOT_FOUND, lars)
        return

    kc_repo = KeycloakRepository(kc_settings)
    keycloak_users = kc_repo.get_all(group=organisation.org_id)

    algoritme_version = get_algoritme_version(db, lars)
    if not algoritme_version:
        logger.error(LOG_ALGORITHM_NOT_FOUND, lars)
        return

    action_history_entry = get_action_history_by_alg_version_id(db, algoritme_version.id)
    if not action_history_entry:
        logger.error(LOG_LAST_EDIT_NOT_FOUND, algoritme_version.id)
        return

    editor_name = action_history_entry.user_id

    time = get_timestamp_now()
    kc_receivers = [user.username for user in keycloak_users]
    receivers = [DEFAULT_RECEIVER, *kc_receivers]
    sender = DEFAULT_SENDER
    subject = f"Self-service afgekeurd: {algoritme_version.name}"

    plain_message = f"""Beste lezer, Er is een algoritme afgekeurd
      van de organisatie {algoritme_version.organization}."""
    html_message = f"""
        <html>
            <body>
                <p> Beste lezer, </p>
                <p>
                    Via het Self-serviceformulier van het Algoritmeregister is een algoritme afgekeurd: {algoritme_version.name}.
                </p>
                <p>
                    De algoritmebeschrijving {algoritme_version.name} [{algoritme_version.lars}] is
                    door {editor_name} van {algoritme_version.organization},
                    op {datetime.date(datetime.now())} om {time}
                    afgekeurd.
                </p>
                <p> Gelieve bij afkeuring contact op te nemen met de algoritmehouder om af te stemmen welke aanpassing
                nodig is. </p>

                <p> Dit is een automatisch bericht. </p>
            </body>
        </html>
        """

    mailing.send_notification_mail(
        receivers=receivers,
        sender=sender,
        subject=subject,
        plain_message=plain_message,
        html_message=html_message,
    )


def handle_publish_self_publish_mail(lars: str, db: Session = Depends(get_db)):
    organisation_repo = OrganisationRepository(db)
    organisation = organisation_repo.get_by_lars(lars)

    if not organisation:
        logger.error(LOG_ORGANISATION_NOT_FOUND, lars)
        return

    algoritme_version = get_algoritme_version(db, lars)
    if not algoritme_version:
        logger.error(LOG_ALGORITHM_NOT_FOUND, lars)
        return

    action_history_entry = get_action_history_by_alg_version_id(db, algoritme_version.id)
    if not action_history_entry:
        logger.error(LOG_LAST_EDIT_NOT_FOUND, algoritme_version.id)
        return

    editor_name = action_history_entry.user_id

    time = get_timestamp_now()
    receivers = [DEFAULT_RECEIVER]
    sender = DEFAULT_SENDER
    subject = f"Self-service publicatie van: {algoritme_version.name}"

    plain_message = f"""Beste Beheerder, Er is een algoritme gepubliceerd
      van de organisatie {algoritme_version.organization}."""
    html_message = f"""
        <html>
            <body>
                <p> Beste Beheerder, </p>
                <p>
                    Via het Self-serviceformulier van het Algoritmeregister is een algoritme gepubliceerd: {algoritme_version.name}.
                </p>
                <p>
                    De algoritmebeschrijving {algoritme_version.name} [{algoritme_version.lars}] is
                    door {editor_name} van {algoritme_version.organization},
                    op {datetime.date(datetime.now())} om {time}
                    succesvol gepubliceerd via het selfservice formulier.
                </p>

                <p> Dit is een automatisch bericht. </p>
            </body>
        </html>
        """

    mailing.send_notification_mail(
        receivers=receivers,
        sender=sender,
        subject=subject,
        plain_message=plain_message,
        html_message=html_message,
    )


def handle_retract_self_publish_mail(lars: str, db: Session = Depends(get_db)):
    organisation_repo = OrganisationRepository(db)
    organisation = organisation_repo.get_by_lars(lars)

    if not organisation:
        logger.error(LOG_ORGANISATION_NOT_FOUND, lars)
        return

    algoritme_version = get_algoritme_version(db, lars)
    if not algoritme_version:
        logger.error("Algoritme_version not found. Retract mail not sent.")
        return

    action_history_entry = get_action_history_by_alg_version_id(db, algoritme_version.id)
    if not action_history_entry:
        logger.error("Last edit of algoritme_version not found. Mail not sent.")
        return

    editor_name = action_history_entry.user_id

    time = get_timestamp_now()

    receivers = [DEFAULT_RECEIVER]
    sender = DEFAULT_SENDER
    subject = f"Self-service ingetrokken: {algoritme_version.name}"
    plain_message = f"""Beste Beheerder, Er is een algoritme ingetrokken
      van de organisatie {algoritme_version.organization}."""
    html_message = f"""
        <html>
            <body>
                <p> Beste Beheerder, </p>
                <p>
                    Via het Self-serviceformulier van het Algoritmeregister is een algoritme ingetrokken: {algoritme_version.name}.
                </p>
                <p>
                    De algoritmebeschrijving: {algoritme_version.name} [{algoritme_version.lars}] is
                    door {editor_name} van {algoritme_version.organization}, op {datetime.date(datetime.now())} om
                      {time} ingetrokken via het selfservice formulier.
                </p>

                <p> Dit is een automatisch bericht. </p>
            </body>
        </html>
        """

    mailing.send_notification_mail(
        receivers=receivers,
        sender=sender,
        subject=subject,
        plain_message=plain_message,
        html_message=html_message,
    )
