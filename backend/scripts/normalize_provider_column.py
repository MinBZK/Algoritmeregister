# Run (from backend/):
#   uv run python -m scripts.normalize_provider_column               # dry-run, stdout only
#   uv run python -m scripts.normalize_provider_column --output imp  # dry-run + imp.csv / imp.xlsx
#   uv run python -m scripts.normalize_provider_column -d F          # apply changes
import argparse
import csv
import sys
from app.db.database import SessionLocal
from app import models
from sqlalchemy import select, func, update as sa_update
from app.schemas.misc import Language
from app.middleware.authorisation.schemas import State
from collections import defaultdict
from rapidfuzz import fuzz

# python -m scripts.normalize_provider_column
EXCEPTIONS_DICT_NLD = {
    "zelf ontwikkeld": "Intern ontwikkeld",
    "zelf ontwikkeld.": "Intern ontwikkeld",
    "in-house ontwikkeld": "Intern ontwikkeld",
    "octobox nederland bv": "Octobox Nederland B.V.",
    "octobox nederland b.v.": "Octobox Nederland B.V.",
    "octobox": "Octobox Nederland B.V.",
}
EXCEPTIONS_DICT_GENERAL = {
    "pinkroccade lg": "PinkRoccade Local Government",
    "oribi b.v. – https://www.oribi.nl": "Oribi B.V.",
    "nvt": "n.v.t.",
    "royal haskoningdhv": "Royal Haskoning DHV (RHDHV)",
    "xxllnc": "xxllnc",
    "open source": "Open Source",
    "brickyard": "Brickyard B.V.",
    "datamask": "DataMask B.V.",
    # Vendor name changes
    "bmconsultants": "OneXillium",
    "bmconsultants bv": "OneXillium",
    "nelen - schuurmans": "Nelen & Schuurmans",
    "edata b.v.": "eData / eSpecialisten",
    "edata - especialisten": "eData / eSpecialisten",
    "especialisten": "eData / eSpecialisten",
    "docdirekt": "Rijksorganisatie voor Informatiehuishouding",
}
standard_providers_list = [
    "OneXillium",
    "xxllnc",
    "PinkRoccade Local Government",
    "Nelen & Schuurmans",
    "Oribi B.V.",
    "Intern ontwikkeld",
    "DataMask B.V.",
    "Zivver",
    "Geronimo.AI",
    "Centric Netherlands BV",
    "Brickyard B.V.",
    "OBI4wan",
    "Octobox",
    "Inforing",
    "eData / eSpecialisten",
    "ReadSpeaker",
    "Identiteit & Diensten",
    "Gemeente Tilburg",
    "Wigo4IT",
    "GouwIT",
    "SmartLockr",
    "Zepcam B.V.",
    "Microsoft",
    "Dariuz",
    "Rijksorganisatie voor Informatiehuishouding",
]


def get_values_provider(db, lang: Language):
    stmt = (
        select(
            models.AlgoritmeVersion.provider,
            models.AlgoritmeVersion.id,
            models.AlgoritmeVersion.name,
            models.Algoritme.lars,
            models.Organisation.org_id,
        )
        .select_from(models.AlgoritmeVersion)
        .join(models.Algoritme, models.AlgoritmeVersion.algoritme_id == models.Algoritme.id)
        .join(models.Organisation, models.Algoritme.organisation_id == models.Organisation.id)
        .where(
            models.AlgoritmeVersion.provider.isnot(None),
            models.AlgoritmeVersion.state == State.PUBLISHED,
            models.AlgoritmeVersion.language == lang,
            func.length(models.AlgoritmeVersion.provider) <= 30,
        )
        .group_by(
            models.AlgoritmeVersion.provider,
            models.AlgoritmeVersion.id,
            models.AlgoritmeVersion.name,
            models.Algoritme.lars,
            models.Organisation.org_id,
        )
    )
    result = db.execute(stmt).all()
    grouped = defaultdict(list)
    for provider, alg_version_id, name, lars, org_id in result:
        grouped[provider.strip()].append((alg_version_id, name, lars, org_id))
    return grouped


def get_exceptions_dict_for_lang(lang: Language):
    exceptions_dict = dict(EXCEPTIONS_DICT_GENERAL)
    if lang == Language.NLD:
        exceptions_dict.update(EXCEPTIONS_DICT_NLD)
    return exceptions_dict


def update_providers_column(
    db, grouped, standard_providers_list, exceptions_dict, dry_run=True, lang=None
):
    total_updates = 0
    impact_rows = []
    for existing_provider, algo_version_entries in grouped.items():
        norm_existing_provider = existing_provider.lower().strip()
        if norm_existing_provider in exceptions_dict:
            best_match = exceptions_dict[norm_existing_provider]
        else:
            best_match = None
            highest_score = 0
            for std_provider in standard_providers_list:
                score = fuzz.ratio(norm_existing_provider, std_provider.lower().strip())
                if score > highest_score:
                    highest_score = score
                    best_match = std_provider
            if highest_score <= 85:
                continue

        if existing_provider.strip() != best_match:
            algo_version_ids = [e[0] for e in algo_version_entries]
            print(
                f"{'Dry-run:' if dry_run else 'Updating:'} {len(algo_version_ids)} rows from '{existing_provider}' -> '{best_match}'"
            )
            total_updates += len(algo_version_ids)

            for _, name, lars, org_id in algo_version_entries:
                impact_rows.append({
                    "lars": lars or "",
                    "organisation": org_id or "",
                    "lang": lang.value if lang else "",
                    "name": name or "",
                    "provider_current": existing_provider.strip(),
                    "provider_correct": best_match,
                })

            if not dry_run:
                stmt = (
                    sa_update(models.AlgoritmeVersion)
                    .where(models.AlgoritmeVersion.id.in_(algo_version_ids))
                    .values(provider=best_match)
                )
                db.execute(stmt)

    if not dry_run:
        db.commit()

    print(f"Total rows affected: {total_updates}")
    return impact_rows


REPORT_FIELDS = ["lars", "organisation", "lang", "name", "provider_current", "provider_correct"]


def write_csv(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"CSV written: {path}")


def write_xlsx(rows: list[dict], path: str) -> None:
    try:
        import openpyxl
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("openpyxl not available — skipping .xlsx output", file=sys.stderr)
        return
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Supplier impact"
    ws.append(REPORT_FIELDS)
    for row in rows:
        ws.append([row[f] for f in REPORT_FIELDS])
    for col_idx in range(1, len(REPORT_FIELDS) + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = 32
    wb.save(path)
    print(f"Excel written: {path}")


def main():
    parser = argparse.ArgumentParser(
        description="Normalize provider column for selection filter"
    )
    parser.add_argument(
        "-d",
        "--dry-run",
        default="T",
        choices=["T", "F"],
        help="Dry-run? T=True, F=False",
    )
    parser.add_argument(
        "--output",
        metavar="BASENAME",
        help="Write impacted descriptions to BASENAME.csv and BASENAME.xlsx",
    )
    args = parser.parse_args()
    dry_run = args.dry_run.upper() == "T"
    db = SessionLocal()
    all_impact_rows: list[dict] = []
    for lang in Language:
        print(f"\n--- Processing language: {lang.name} ---")
        exceptions_dict = get_exceptions_dict_for_lang(lang)
        grouped = get_values_provider(db, lang)
        rows = update_providers_column(
            db, grouped, standard_providers_list, exceptions_dict, dry_run, lang=lang
        )
        all_impact_rows.extend(rows)
    db.close()
    if args.output and all_impact_rows:
        write_csv(all_impact_rows, f"{args.output}.csv")
        write_xlsx(all_impact_rows, f"{args.output}.xlsx")


if __name__ == "__main__":
    main()
