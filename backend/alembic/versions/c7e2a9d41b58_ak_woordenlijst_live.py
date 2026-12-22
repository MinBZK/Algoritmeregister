"""ak_woordenlijst_live

Revision ID: c7e2a9d41b58
Revises: b3c9e1f7a2d4
Create Date: 2026-10-20 15:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

revision = "c7e2a9d41b58"
down_revision = "b3c9e1f7a2d4"
branch_labels = None
depends_on = None

PAGE_PATH = "/soorten-algoritmes-en-ai/definities"
BLOCK = '<div class="ak-glossary-block"></div>'
EDITOR = "ICTU DevOps"


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            WITH page AS (
                SELECT p.id, r.title, r.summary, r.toelichting
                FROM ak_page p
                JOIN ak_page_revision r ON r.id = p.published_revision_id
                WHERE p.path = :path
                  AND ltrim(r.body, E' \\t\\r\\n') LIKE '| Begrip | Definitie |%'
            ), new_revision AS (
                INSERT INTO ak_page_revision (
                    page_id, revision_number, title, summary, toelichting,
                    body, body_html, rendered_dt, edited_by, edit_comment, create_dt
                )
                SELECT
                    page.id,
                    (SELECT max(revision_number) + 1 FROM ak_page_revision
                     WHERE page_id = page.id),
                    page.title, page.summary, page.toelichting,
                    :block, :block, now(), :editor,
                    'Vaste tabel vervangen door de woordenlijst uit de database',
                    now()
                FROM page
                RETURNING id, page_id
            )
            UPDATE ak_page
            SET published_revision_id = new_revision.id, cms_owned = true
            FROM new_revision
            WHERE ak_page.id = new_revision.page_id
            """
        ).bindparams(path=PAGE_PATH, block=BLOCK, editor=EDITOR)
    )


def downgrade() -> None:
    # Only undone while the migration's revision is still the live one: if an
    # editor has published since, their version stays.
    op.execute(
        sa.text(
            """
            WITH migrated AS (
                SELECT p.id AS page_id, r.id AS revision_id, r.revision_number
                FROM ak_page p
                JOIN ak_page_revision r ON r.id = p.published_revision_id
                WHERE p.path = :path AND r.edited_by = :editor AND r.body = :block
            ), previous AS (
                SELECT DISTINCT ON (m.page_id) m.page_id, m.revision_id, r.id AS previous_id
                FROM migrated m
                JOIN ak_page_revision r
                  ON r.page_id = m.page_id AND r.revision_number < m.revision_number
                ORDER BY m.page_id, r.revision_number DESC
            ), repointed AS (
                UPDATE ak_page SET published_revision_id = previous.previous_id
                FROM previous WHERE ak_page.id = previous.page_id
                RETURNING previous.revision_id
            )
            DELETE FROM ak_page_revision
            WHERE id IN (SELECT revision_id FROM repointed)
            """
        ).bindparams(path=PAGE_PATH, block=BLOCK, editor=EDITOR)
    )
