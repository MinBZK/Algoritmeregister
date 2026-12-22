"""add jeugdzorgregio organisations

Revision ID: a1ebc1b86c14
Revises: f38b193ceaa4
Create Date: 2026-06-05 12:16:35.630276

Adds the 33 jeugdzorgregio's that the VNG dashboard recognises but that are
absent from the register (the other 9 of the 42 regions are linked to an
existing jeugd organisation). They get a self-assigned 6-digit org_id — the
existing convention for organisations without a TOOI/KVK identity — so the
jeugdzorgregio map can show their joined/publication status instead of
permanently "niet aangesloten".

Mirrors create_org (app/controllers/organisation/webform.py): one `organisation`
row + one Dutch `organisation_details` row each. Keep NEW_ORGS in lockstep with
ORG_ID_OVERRIDES in backend/etl/scripts/build_jeugdzorgregios_csv.py.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "a1ebc1b86c14"
down_revision = "f38b193ceaa4"
branch_labels = None
depends_on = None


# (org_id, code, name)
NEW_ORGS: list[tuple[str, str, str]] = [
    ("953809", "jeugdzorgregio-haarlemmermeer", "Haarlemmermeer"),
    ("850246", "jeugdzorgregio-midden-limburg-oost", "Midden Limburg Oost"),
    ("687044", "jeugdzorgregio-midden-limburg-west", "Midden Limburg West"),
    ("984368", "jeugdzorgregio-regio-achterhoek", "Regio Achterhoek"),
    (
        "243972",
        "jeugdzorgregio-regio-alkmaar-noord-kennemerland",
        "Regio Alkmaar/Noord - Kennemerland",
    ),
    ("387594", "jeugdzorgregio-regio-amsterdam-amstelland", "Regio Amsterdam - Amstelland"),
    ("213378", "jeugdzorgregio-regio-arnhem", "Regio Arnhem"),
    ("299356", "jeugdzorgregio-regio-drenthe", "Regio Drenthe"),
    ("161523", "jeugdzorgregio-regio-eemland", "Regio Eemland"),
    ("775125", "jeugdzorgregio-regio-flevoland", "Regio Flevoland"),
    ("234935", "jeugdzorgregio-regio-friesland", "Regio Friesland"),
    ("903495", "jeugdzorgregio-regio-gooi-en-vechtstreek", "Regio Gooi en Vechtstreek"),
    ("444047", "jeugdzorgregio-regio-groningen", "Regio Groningen"),
    ("700996", "jeugdzorgregio-regio-holland-rijnland", "Regio Holland - Rijnland"),
    ("879828", "jeugdzorgregio-regio-kop-van-noord-holland", "Regio Kop van Noord - Holland"),
    ("445959", "jeugdzorgregio-regio-lekstroom", "Regio Lekstroom"),
    ("199116", "jeugdzorgregio-regio-midden-brabant", "Regio Midden Brabant"),
    ("199854", "jeugdzorgregio-regio-midden-ijssel-oost-veluwe", "Regio Midden IJssel/Oost Veluwe"),
    (
        "499784",
        "jeugdzorgregio-regio-midden-kennemerland-ijmond",
        "Regio Midden - Kennemerland ( IJmond)",
    ),
    ("589903", "jeugdzorgregio-regio-nijmegen", "Regio Nijmegen"),
    ("913250", "jeugdzorgregio-regio-noord-limburg", "Regio Noord Limburg"),
    ("780471", "jeugdzorgregio-regio-noord-veluwe", "Regio Noord Veluwe"),
    ("146015", "jeugdzorgregio-regio-rivierenland", "Regio Rivierenland"),
    ("868178", "jeugdzorgregio-regio-twente", "Regio Twente"),
    ("244681", "jeugdzorgregio-regio-utrecht-west", "Regio Utrecht West"),
    ("376058", "jeugdzorgregio-regio-west-brabant-oost", "Regio West - Brabant Oost"),
    ("275133", "jeugdzorgregio-regio-west-brabant-west", "Regio West - Brabant West"),
    ("135689", "jeugdzorgregio-regio-west-friesland", "Regio West - Friesland"),
    ("934260", "jeugdzorgregio-regio-zaanstreek-waterland", "Regio Zaanstreek - Waterland"),
    ("540138", "jeugdzorgregio-regio-zeeland", "Regio Zeeland"),
    ("303218", "jeugdzorgregio-regio-zuid-kennemerland", "Regio Zuid - Kennemerland"),
    ("453044", "jeugdzorgregio-regio-zuid-oost-brabant", "Regio Zuid - Oost Brabant"),
    ("368928", "jeugdzorgregio-regio-zuid-oost-utrecht", "Regio Zuid - Oost Utrecht"),
]


def upgrade() -> None:
    conn = op.get_bind()
    for org_id, code, name in NEW_ORGS:
        if conn.execute(
            sa.text("SELECT 1 FROM organisation WHERE org_id = :org_id"), {"org_id": org_id}
        ).first():
            continue
        new_id = conn.execute(
            sa.text(
                "INSERT INTO organisation (code, org_id, roo_type, official_name, flow, show_page) "
                "VALUES (:code, :org_id, 'Regionaal samenwerkingsorgaan', :name, 'ictu_last', false) "
                "RETURNING id"
            ),
            {"code": code, "org_id": org_id, "name": name},
        ).scalar_one()
        conn.execute(
            sa.text(
                "INSERT INTO organisation_details (organisation_id, language, name) "
                "VALUES (:organisation_id, 'NLD', :name)"
            ),
            {"organisation_id": new_id, "name": name},
        )


def downgrade() -> None:
    conn = op.get_bind()
    org_ids = [org_id for org_id, _, _ in NEW_ORGS]
    conn.execute(
        sa.text(
            "DELETE FROM organisation_details WHERE organisation_id IN "
            "(SELECT id FROM organisation WHERE org_id = ANY(:org_ids))"
        ),
        {"org_ids": org_ids},
    )
    conn.execute(
        sa.text("DELETE FROM organisation WHERE org_id = ANY(:org_ids)"),
        {"org_ids": org_ids},
    )
