"""add tax collaboration organisations

Revision ID: f38b193ceaa4
Revises: a1b2c3d4e5f6
Create Date: 2026-06-03 10:47:50.633218

Adds the municipal tax collaborations (gemeentelijke samenwerkingsverbanden
belastingen) that the VNG dashboard recognises but that are absent from TOOI and
the register. They get a self-assigned 6-digit org_id — the existing convention
for organisations without a TOOI/KVK identity — so the tax-collaboration map can
show their joined/publication status instead of permanently "niet aangesloten".

Mirrors the canonical create_org flow (app/controllers/organisation/webform.py):
one `organisation` row + one Dutch `organisation_details` row each.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "f38b193ceaa4"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


# (org_id, code, name). org_ids are fixed so the ETL override map and every
# environment stay in sync. Keep in lockstep with ORG_ID_OVERRIDES in
# backend/etl/scripts/build_belastingsamenwerkingen_csv.py.
TAX_COLLAB_ORGS: list[tuple[str, str, str]] = [
    (
        "339638",
        "belastingen-goirle-hilvarenbeek-oisterwijk",
        "Belastingen Goirle Hilvarenbeek Oisterwijk",
    ),
    (
        "644932",
        "belastingsamenwerking-overbetuwe-lingewaard",
        "Belastingsamenwerking Overbetuwe Lingewaard",
    ),
    ("197727", "samenwerking-deventer-olst-wijhe-raalte", "Deventer, Olst-Wijhe, Raalte"),
    ("114064", "samenwerking-dordrecht-gbd", "Dordrecht/GBD"),
    (
        "658563",
        "samenwerking-alphen-aan-den-rijn-kaag-en-braassem",
        "Samenwerking Alphen aan den Rijn Kaag en Braassem",
    ),
    (
        "340356",
        "samenwerking-belastingen-walcheren-en-schouwen-duiveland",
        "Samenwerking Belastingen Walcheren en Schouwen-Duiveland",
    ),
    ("655547", "samenwerking-drentsche-aa", "Samenwerking Drentsche Aa"),
    ("993418", "samenwerking-ede-en-rhenen", "Samenwerking Ede en Rhenen"),
    (
        "766008",
        "samenwerking-elburg-hattem-heerde-en-oldebroek",
        "Samenwerking Elburg Hattem Heerde en Oldebroek",
    ),
    ("118526", "samenwerking-hilversum-wijdemeren", "Samenwerking Hilversum Wijdemeren"),
    ("572449", "samenwerking-owo-gemeenten", "Samenwerking OWO gemeenten"),
    ("961735", "samenwerking-woerden-oudewater", "Samenwerking Woerden Oudewater"),
    ("184437", "samenwerking-zwartewaterland-staphorst", "Samenwerking Zwartewaterland Staphorst"),
]


def upgrade() -> None:
    conn = op.get_bind()
    for org_id, code, name in TAX_COLLAB_ORGS:
        # Idempotent: skip if this org_id already exists in the target environment.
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
    org_ids = [org_id for org_id, _, _ in TAX_COLLAB_ORGS]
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
