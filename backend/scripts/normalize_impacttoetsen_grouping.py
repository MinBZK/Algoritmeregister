"""
Normalizes the impacttoetsen_grouping column in algoritme_version.

Run:
    uv run python -m scripts.normalize_impacttoetsen_grouping --dry-run T
    uv run python -m scripts.normalize_impacttoetsen_grouping --dry-run F
"""

import argparse
import copy
from app.db.database import SessionLocal
from app.models import AlgoritmeVersion
from app.schemas.misc import (
    Language,
    standard_impact_assessment_titles_mapping,
)
from sqlalchemy import select
from etl.logger import get_logger

logger = get_logger(__name__)

# Maps non-canonical NLD titles (after strip) to their canonical NLD form.
# Only include mappings with ≥90% confidence.
NORMALIZATION_MAP: dict[str, str] = {
    # --- DPIA variants ---
    "DPIA": "Data Protection Impact Assessment (DPIA)",
    # GEB = Gegevensbeschermingseffectbeoordeling, Dutch acronym for DPIA
    "GEB": "Data Protection Impact Assessment (DPIA)",
    "Data Protection Impact Asssesment (DPIA)": "Data Protection Impact Assessment (DPIA)",
    "Data protection impact assessment (DPIA)": "Data Protection Impact Assessment (DPIA)",
    "Data Protection Impact Assessment (DPIA) ??": "Data Protection Impact Assessment (DPIA)",
    "(abbreviated) Data Protection Impact Assessment (DPIA)": "Data Protection Impact Assessment (DPIA)",
    "(verkorte) Data Protection Impact Assessment (DPIA)": "Data Protection Impact Assessment (DPIA)",
    # --- IAMA variants ---
    "IAMA": "Impact Assessment Mensenrechten en Algoritmes (IAMA)",
    "Imact Assessment Mensenrechten en Algoritmes (IAMA)": "Impact Assessment Mensenrechten en Algoritmes (IAMA)",
    # --- AIIA variants (typo: missing 's' in Assessment) ---
    "AI Impact Assesment (AIIA)": "AI Impact Assessment (AIIA)",
    "AIIA": "AI Impact Assessment (AIIA)",
    # --- FRAIA variants ---
    "FRAIA": "Fundamentele Rechten en Algoritme Impact Assessment (FRAIA)",
    # --- Pre-scan DPIA variants ---
    "Pre-DPIA": "Pre-scan DPIA",
    "PRE-DPIA": "Pre-scan DPIA",
    "Prescan DPIA": "Pre-scan DPIA",
    "Pre DPIA": "Pre-scan DPIA",
    # --- Utrecht Uthiek Assessment (extra 's') ---
    "Utrechts Uthiek Assessment": "Utrecht Uthiek Assessment",
    # --- DEDA variants ---
    "DEDA": "De Ethische Data Assistant (DEDA)",
    "The Ethical Data Assistant (DEDA)": "De Ethische Data Assistant (DEDA)",
    # --- Ethische Bijsluiter (missing "De") ---
    "Ethische Bijsluiter": "De Ethische Bijsluiter",
    # --- EIA variants ---
    "EIA": "Ethische Impact Assessment (EIA)",
    "Ethische Impact Assessment": "Ethische Impact Assessment (EIA)",
    # --- BIA variants ---
    "BIA": "Business Impact Analyse (BIA)",
    "BIA checklist": "Business Impact Analyse (BIA)",
    # --- ICO Wizard variants ---
    "ICO Wizard (BIO)": "Inkoopeisen Cybersecurity Overheid Wizard (ICO Wizard)",
    "ICO Wizard??": "Inkoopeisen Cybersecurity Overheid Wizard (ICO Wizard)",
    # --- IRAM ---
    "IRAM": "Information Risk Analysis Method (IRAM)",
    # --- Anonimiseringssoftware variants (NLD, ENG, FRY rows) ---
    "DPIA anonimiseringssoftware": "Data Protection Impact Assessment (DPIA)",
    "DEDA anonimiseringssoftware": "De Ethische Data Assistant (DEDA)",
    "DPIA anonymisation software": "Data Protection Impact Assessment (DPIA)",
    "DEDA anonymisation software": "De Ethische Data Assistant (DEDA)",
    # --- Toetsingskader Algemene Rekenkamer variants ---
    "De Arbeidsinspectie heeft gebruik gemaakt van het Toetsingskader Algoritmes van de Algemene Rekenkamer": "Toetsingskader Algemene Rekenkamer",
    # --- Scoped DPIA variants ---
    "DPIA checklist": "Data Protection Impact Assessment (DPIA)",
    "DPIA intern": "Data Protection Impact Assessment (DPIA)",
    "DPIA Fietsprioritering": "Data Protection Impact Assessment (DPIA)",
    "DPIA intake schuldhulpverlening": "Data Protection Impact Assessment (DPIA)",
}

# Reverse lookup: canonical NLD label → enum key
_nld_to_enum = {
    label: key
    for key, label in standard_impact_assessment_titles_mapping[Language.NLD].items()
}


def normalize_title(title: str, language: Language) -> str:
    """Return the normalized title for the given language.

    Steps:
    1. Strip whitespace and trailing period.
    2. Apply NLD normalization map (abbreviations are language-neutral in practice).
    3. If the result is a canonical NLD title, convert to the target language form.
    4. Otherwise return the cleaned/mapped title as-is.
    """
    clean = title.strip().rstrip(".")
    canonical_nld = NORMALIZATION_MAP.get(clean, clean)

    enum_key = _nld_to_enum.get(canonical_nld)
    if enum_key is not None:
        return standard_impact_assessment_titles_mapping[language][enum_key]

    return canonical_nld


def normalize_versions(db, language: Language, dry_run: bool) -> int:
    stmt = select(AlgoritmeVersion).where(AlgoritmeVersion.language == language)
    versions = db.execute(stmt).scalars().all()

    total_rows_changed = 0
    for version in versions:
        if not version.impacttoetsen_grouping:
            continue

        new_grouping = []
        changed = False
        for entry in version.impacttoetsen_grouping:
            entry_copy = copy.deepcopy(entry)
            old_title = entry_copy.get("title", "")
            new_title = normalize_title(old_title, language)
            if new_title != old_title:
                logger.info(
                    f"[{language}] algo_version_id={version.id}: "
                    f"'{old_title}' → '{new_title}'"
                )
                entry_copy["title"] = new_title
                changed = True
            new_grouping.append(entry_copy)

        if changed:
            total_rows_changed += 1
            logger.info(
                f"Before [{language}] algo_version_id={version.id}: "
                f"{version.impacttoetsen_grouping}"
            )
            logger.info(
                f"After  [{language}] algo_version_id={version.id}: {new_grouping}"
            )
            if not dry_run:
                version.impacttoetsen_grouping = new_grouping

    if not dry_run:
        db.commit()

    return total_rows_changed


def main():
    parser = argparse.ArgumentParser(
        description="Normalize impacttoetsen_grouping titles across all languages."
    )
    parser.add_argument(
        "-d",
        "--dry-run",
        default="T",
        choices=["T", "F"],
        help="Dry-run? T=True (default), F=False",
    )
    args = parser.parse_args()
    dry_run = args.dry_run.upper() == "T"

    if dry_run:
        logger.info("Running in DRY-RUN mode — no changes will be written.")
    else:
        logger.info("Running in LIVE mode — changes will be committed to the database.")

    db = SessionLocal()
    try:
        total = 0
        for language in Language:
            logger.info(f"--- Processing language: {language.name} ---")
            count = normalize_versions(db, language, dry_run)
            logger.info(f"Rows changed for {language.name}: {count}")
            total += count
        logger.info(f"Total rows changed across all languages: {total}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
