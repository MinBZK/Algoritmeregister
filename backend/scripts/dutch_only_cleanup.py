# One-off script: reduce the register's database content to Dutch.
#
# Run (from backend/):
#   uv run python -m scripts.dutch_only_cleanup            # apply
#   uv run python -m scripts.dutch_only_cleanup --dry-run  # counts only
#
# Steps, in this order:
#   1. Delete every non-NLD row from the language-scoped tables.
#   2. Rewrite the two full-text-search trigger functions so they do not compare
#      `language` against 'ENG'/'FRY' nor read `lang`. This MUST happen before
#      steps 3 and 5: a plpgsql body is not dependency-checked, so a stale
#      trigger keeps referencing what they remove. Without
#      those values in the enum type, such a comparison raises
#      `invalid input value for enum language` on every insert/update.
#   3. Narrow the `language` enum type to NLD only (Postgres cannot drop enum
#      values in place, so the type is recreated and the columns re-pointed).
#   4. Drop the ENG and FRY text search configurations and the Frisian thesaurus
#      dictionary, which nothing references.
#   5. Drop the redundant `algoritme_version.lang` column.
#
# The `language` column itself is kept: the public API paths carry a `{language}`
# segment, which accepts NLD only.
import argparse

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import SessionLocal

# Tables carrying a `language` column typed by the `language` enum.
LANGUAGE_TABLES = (
    "algoritme_version",
    "organisation_details",
    "precomputed_values",
    "broken_links",
)

# The concatenated field list the algoritme_version vector is built from. Must
# match the field list in the trigger it replaces, so vector contents stay equal.
_ALGORITME_VERSION_VECTOR_FIELDS = """
    COALESCE(NEW.name,'') || ' ' || COALESCE(NEW.organization,'') || ' ' || COALESCE(NEW.department,'') || ' ' ||
    COALESCE(NEW.description_short,'') || ' ' || COALESCE(NEW.type,'') || ' ' ||  COALESCE(NEW.category,'') || ' ' ||
    COALESCE(NEW.website,'') || ' ' || COALESCE(NEW.status,'') || ' ' || COALESCE(NEW.goal,'') || ' ' || COALESCE(NEW.impact,'') || ' ' ||
    COALESCE(NEW.proportionality,'') || ' ' || COALESCE(NEW.decision_making_process,'') || ' ' || COALESCE(NEW.documentation,'') || ' ' ||
    COALESCE(NEW.competent_authority,'') || ' ' || COALESCE(NEW.lawful_basis,'') || ' ' || COALESCE(NEW.iama,'') || ' ' ||
    COALESCE(NEW.iama_description,'') || ' ' || COALESCE(NEW.dpia_description,'') || ' ' || COALESCE(NEW.objection_procedure,'') || ' ' ||
    COALESCE(NEW.standard_version,'') || ' ' || COALESCE(NEW.url,'') || ' ' || COALESCE(NEW.contact_email,'') || ' ' ||
    COALESCE(NEW.area,'') || ' ' || COALESCE(NEW.revision_date,'') || ' ' ||
    COALESCE(NEW.description,'') || ' ' || COALESCE(NEW.application_url,'') || ' ' || COALESCE(NEW.publiccode,'') || ' ' ||
    COALESCE(NEW.source_data,'') || ' ' || COALESCE(NEW.methods_and_models,'') || ' ' || COALESCE(NEW.monitoring,'') || ' ' ||
    COALESCE(NEW.human_intervention,'') || ' ' || COALESCE(NEW.risks,'') || ' ' || COALESCE(NEW.performance_standard,'') || ' ' ||
    COALESCE(NEW.provider,'') || ' ' || COALESCE(NEW.process_index_url,'') || ' ' || COALESCE(NEW.tags,'') || ' ' ||
    COALESCE(NEW.begin_date,'') || ' ' || COALESCE(NEW.end_date,'') || ' ' || COALESCE(NEW.lawful_basis_link,'') || ' ' ||
    COALESCE(NEW.impacttoetsen,'') || ' ' || COALESCE(NEW.source_data_link,'') || ' ' || COALESCE(NEW.publication_category,'') || ' ' ||
    COALESCE(NEW.lawful_basis_grouping,'[]') || ' ' || COALESCE(NEW.impacttoetsen_grouping,'[]') || ' ' || COALESCE(NEW.source_data_grouping,'[]')
"""


def report_counts(session: Session) -> int:
    """Print how many non-NLD rows each table holds. Returns the total."""
    total = 0
    for table in LANGUAGE_TABLES:
        count = session.execute(
            text(f"SELECT count(*) FROM {table} WHERE language != 'NLD'")
        ).scalar_one()
        print(f"  {table}: {count} non-NLD rows")
        total += count
    print(f"  total: {total}")
    return total


def delete_non_dutch_rows(session: Session) -> None:
    for table in LANGUAGE_TABLES:
        result = session.execute(text(f"DELETE FROM {table} WHERE language != 'NLD'"))
        print(f"  deleted {result.rowcount} rows from {table}")


def rewrite_vector_triggers(session: Session) -> None:
    """Recreate both vector trigger functions using the NLD config unconditionally."""
    session.execute(
        text("""
        CREATE OR REPLACE FUNCTION update_vector_org() RETURNS TRIGGER AS $$
        BEGIN
          NEW.vector := to_tsvector('NLD'::regconfig, COALESCE(NEW.name,''));
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    )
    session.execute(
        text(f"""
        CREATE OR REPLACE FUNCTION update_vector() RETURNS TRIGGER AS $$
        BEGIN
          NEW.vector := to_tsvector('NLD'::regconfig, {_ALGORITME_VERSION_VECTOR_FIELDS});
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    )
    print("  rewrote update_vector() and update_vector_org()")


def narrow_language_enum(session: Session) -> None:
    session.execute(text("ALTER TYPE language RENAME TO language_old"))
    session.execute(text("CREATE TYPE language AS ENUM ('NLD')"))
    for table in LANGUAGE_TABLES:
        session.execute(
            text(
                f"ALTER TABLE {table} ALTER COLUMN language "
                f"TYPE language USING language::text::language"
            )
        )
    session.execute(text("DROP TYPE language_old"))
    print("  language enum narrowed to ('NLD')")


def drop_unused_text_search_objects(session: Session) -> None:
    for statement in (
        "DROP TEXT SEARCH CONFIGURATION IF EXISTS FRY",
        "DROP TEXT SEARCH DICTIONARY IF EXISTS frisian_syn_thesaurus",
        "DROP TEXT SEARCH CONFIGURATION IF EXISTS ENG",
        "DROP TEXT SEARCH DICTIONARY IF EXISTS english_hunspell",
        "DROP TEXT SEARCH DICTIONARY IF EXISTS english_syn_thesaurus",
    ):
        session.execute(text(statement))
    print("  dropped ENG/FRY text search configurations and dictionaries")


def drop_lang_column(session: Session) -> None:
    """Drop `algoritme_version.lang`, the standard's "Taal" field.

    Redundant: it only ever held a language code for a register that publishes in
    one language. Fresh databases no longer create the column at all, so this is
    what converges an existing one.
    """
    session.execute(text("ALTER TABLE algoritme_version DROP COLUMN IF EXISTS lang"))
    print("  dropped algoritme_version.lang")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Remove all English and Frisian content and narrow the language enum to NLD. "
            "Applies the changes unless --dry-run is given."
        )
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only report how many non-NLD rows exist; make no changes.",
    )
    args = parser.parse_args()
    dry_run = args.dry_run

    db = SessionLocal()
    try:
        print("Current non-NLD content:")
        report_counts(db)

        if dry_run:
            print("\nDry-run: no changes made. Re-run without --dry-run to apply.")
            return

        print("\n1. Deleting non-NLD rows")
        delete_non_dutch_rows(db)
        print("2. Rewriting full-text-search triggers")
        rewrite_vector_triggers(db)
        print("3. Narrowing the language enum")
        narrow_language_enum(db)
        print("4. Dropping unused text search objects")
        drop_unused_text_search_objects(db)
        print("5. Dropping the redundant lang column")
        drop_lang_column(db)

        db.commit()
        print("\nDone.")
    except Exception:
        db.rollback()
        print("\nFailed — rolled back, no changes applied.")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
