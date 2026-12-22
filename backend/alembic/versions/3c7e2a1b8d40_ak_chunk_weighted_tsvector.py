"""ak_chunk krijgt een opgeslagen, gewogen tsvector

Revision ID: 3c7e2a1b8d40
Revises: 2b5c1d9e4f70
Create Date: 2026-09-01

De tekstleg rangschikte met ts_rank_cd over to_tsvector(content), berekend
per rij bij elke vraag: de GIN-index versnelt het filter, niet het rangschikken.
Opgeslagen scheelt dat werk, en met de titel op gewicht A wint een pagina die
de zeldzame term in zijn titel draagt van een pagina die hem terloops noemt.
"""

import sqlalchemy as sa
from alembic import op

revision = "3c7e2a1b8d40"
down_revision = "2b5c1d9e4f70"
branch_labels = None
depends_on = None

_EXPRESSION = (
    "setweight(to_tsvector('NLD'::regconfig, coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('NLD'::regconfig, content), 'B')"
)


def upgrade() -> None:
    op.execute(
        f"ALTER TABLE ak_chunk ADD COLUMN content_tsv tsvector "
        f"GENERATED ALWAYS AS ({_EXPRESSION}) STORED"
    )
    op.create_index(
        "ak_chunk_content_tsv_gin",
        "ak_chunk",
        ["content_tsv"],
        postgresql_using="gin",
    )
    # De expressie-index eronder wordt niet meer geraadpleegd.
    op.drop_index("ak_chunk_content_tsv_idx", table_name="ak_chunk")


def downgrade() -> None:
    op.execute(
        "CREATE INDEX ak_chunk_content_tsv_idx ON ak_chunk "
        "USING gin (to_tsvector('NLD'::regconfig, content))"
    )
    op.drop_index("ak_chunk_content_tsv_gin", table_name="ak_chunk")
    op.drop_column("ak_chunk", "content_tsv")
