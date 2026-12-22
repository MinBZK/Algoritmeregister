"""pg_trgm voor het opzoeken van organisatie-, leverancier- en ministerienamen

De assistent legt een genoemde naam op de namen in het register met
word_similarity (app/crud/organisation.py, app/crud/algoritme_version.py).
Lokaal stond de extensie er al; een verse database heeft hem niet.

Revision ID: 3d6b8f2a91c4
Revises: 9172dc839387
Create Date: 2026-09-10 18:30:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "3d6b8f2a91c4"
down_revision = "9172dc839387"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")


def downgrade() -> None:
    # Andere objecten kunnen de extensie gebruiken; laten staan is veiliger dan DROP.
    pass
