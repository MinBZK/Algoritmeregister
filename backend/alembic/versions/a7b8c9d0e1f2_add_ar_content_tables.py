"""add_ar_content_tables

Brok 1.5 of the Algoritmekader integration: the datamodel for existing AR
static content (footer, FAQ, homepage blocks), at the time managed by the
legacy text_loader system via a JSON blob on a PVC. Unlike brok 1.1-1.4,
this does not depend on
``ak_page`` — it is its own flat, multilingual domain (``ar_content_``
prefix). See the internal design notes, section A2.

Two things worth knowing when reading this:

* ``ar_content_field.published_revision_id`` and
  ``ar_content_revision.field_id`` reference each other, the same circular
  situation as ``ak_page``/``ak_page_revision`` in brok 1.1: the FK is added
  after both tables exist and dropped first on the way down.
* ``language`` is a plain ``VARCHAR(3)``, not an enum — the source data
  includes ``pap`` (Papiaments) alongside ``nl``/``en``/``fy``.

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-07-31 20:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "a7b8c9d0e1f2"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ar_content_group",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_key", sa.VARCHAR(length=255), nullable=False),
        sa.Column("description", sa.VARCHAR(length=1024), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_key", name="ar_content_group_key_uc"),
    )
    op.create_index(op.f("ix_ar_content_group_id"), "ar_content_group", ["id"], unique=False)

    op.create_table(
        "ar_content_field",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("field_key", sa.VARCHAR(length=255), nullable=False),
        sa.Column("language", sa.VARCHAR(length=3), nullable=False),
        sa.Column("published_revision_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["ar_content_group.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "group_id", "field_key", "language", name="ar_content_field_group_key_lang_uc"
        ),
    )
    op.create_index(op.f("ix_ar_content_field_id"), "ar_content_field", ["id"], unique=False)
    op.create_index(
        op.f("ix_ar_content_field_group_id"), "ar_content_field", ["group_id"], unique=False
    )

    op.create_table(
        "ar_content_revision",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("field_id", sa.Integer(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("edited_by", sa.VARCHAR(length=255), nullable=True),
        sa.Column(
            "create_dt",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["field_id"], ["ar_content_field.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("field_id", "revision_number", name="ar_content_revision_number_uc"),
    )
    op.create_index(op.f("ix_ar_content_revision_id"), "ar_content_revision", ["id"], unique=False)
    op.create_index(
        op.f("ix_ar_content_revision_field_id"), "ar_content_revision", ["field_id"], unique=False
    )

    # Added last: ar_content_revision has to exist before ar_content_field can
    # point at it.
    op.create_foreign_key(
        "ar_content_field_published_revision_fk",
        "ar_content_field",
        "ar_content_revision",
        ["published_revision_id"],
        ["id"],
        ondelete="set null",
    )


def downgrade() -> None:
    # Break the cycle first, otherwise neither table can be dropped.
    op.drop_constraint(
        "ar_content_field_published_revision_fk", "ar_content_field", type_="foreignkey"
    )

    op.drop_index(op.f("ix_ar_content_revision_field_id"), table_name="ar_content_revision")
    op.drop_index(op.f("ix_ar_content_revision_id"), table_name="ar_content_revision")
    op.drop_table("ar_content_revision")

    op.drop_index(op.f("ix_ar_content_field_group_id"), table_name="ar_content_field")
    op.drop_index(op.f("ix_ar_content_field_id"), table_name="ar_content_field")
    op.drop_table("ar_content_field")

    op.drop_index(op.f("ix_ar_content_group_id"), table_name="ar_content_group")
    op.drop_table("ar_content_group")
