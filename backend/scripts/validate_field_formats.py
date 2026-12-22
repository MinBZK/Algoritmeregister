"""
Validate and optionally fix field format errors in algoritme_version rows.

Default (dry-run): reports all invalid fields with suggested corrections as .xlsx and .csv.
With --apply: writes auto-fixable values to the database and reports what still needs manual correction.

Safe auto-fixes:
  - Date fields (begin_date, end_date):
      MM-YYYY        → YYYY-MM
      MM-YY          → 20YY-MM  (only when YY > 12, i.e. unambiguous)
      YYYY/M         → YYYY-MM
      YYYY           → YYYY-01
      YYYYMM         → YYYY-MM  (6-digit, e.g. 202501)
      MMYYYY         → YYYY-MM  (6-digit, e.g. 032024)
      DDMMYY         → 20YY-MM  (6-digit no-sep, e.g. 290925, 010719)
      D-M-YY         → 20YY-MM  (day-first with separators, e.g. 1-3-22)
      D-M-YYYY       → YYYY-MM  (day-first with separators, e.g. 1-6-2024)
      DMMYYYY        → YYYY-MM  (7-digit no-sep, e.g. 1012019)
      jan/feb/…-YY   → 20YY-MM  (Dutch month abbreviation + 2-digit year)
      jan/feb/…-YYYY → YYYY-MM  (Dutch month abbreviation + 4-digit year)
      YYYY-Q1/2/3/4  → YYYY-MM  (quarter → first month: Q1=01, Q2=04, Q3=07, Q4=10)
  - URL fields (website, url, process_index_url, publiccode) and list-with-links link columns:
      www.x    → https://www.x

Everything else is left untouched and reported as needing manual correction.
contact_email is validated but never auto-fixed.

Run (from backend/):
    uv run python -m scripts.validate_field_formats
    uv run python -m scripts.validate_field_formats --type dates
    uv run python -m scripts.validate_field_formats --type dates --output invalid_dates
    uv run python -m scripts.validate_field_formats --apply
    uv run python -m scripts.validate_field_formats --apply --type dates

--output writes both BASENAME.xlsx (Excel-safe, no auto-conversion) and BASENAME.csv (UTF-8 BOM).
In --apply mode output goes to stdout; redirect if needed.
"""

import csv
import re
import sys
from argparse import ArgumentParser
from datetime import datetime, timezone

from sqlalchemy import and_, func, select
from sqlalchemy.orm import joinedload

from app.db.database import SessionLocal
from app.domain.enums import Language
from app.models import AlgoritmeVersion

DATE_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
SWAPPED_DATE_RE = re.compile(r"^(0?[1-9]|1[0-2])[-\s/](\d{4})$")
SWAPPED_DATE_2Y_RE = re.compile(r"^(0?[1-9]|1[0-2])[-\s/](1[3-9]|[2-9]\d)$")
CORRECT_ORDER_RE = re.compile(r"^(\d{4})[-\s/\t](0?[1-9]|1[0-2])$")
YEAR_ONLY_RE = re.compile(r"^\d{4}$")
# 6-digit no-separator: YYYYMM (e.g. 202501) and MMYYYY (e.g. 032024)
YYYYMM_RE = re.compile(r"^((?:19|20)\d{2})(0[1-9]|1[0-2])$")
MMYYYY_RE = re.compile(r"^(0[1-9]|1[0-2])((?:19|20)\d{2})$")
# 6-digit DDMMYY no-separator (e.g. 290925, 010719); checked after YYYYMM/MMYYYY
DDMMYY_RE = re.compile(r"^(\d{2})(0[1-9]|1[0-2])(\d{2})$")
# 7-digit DMMYYYY no-separator (e.g. 1012019, 1062024)
DMMYYYY_RE = re.compile(r"^\d(0[1-9]|1[0-2])((?:19|20)\d{2})$")
# Day-first with separators: D-M-YY and D-M-YYYY (e.g. 1-3-22, 20-7-23, 1-6-2024)
DAY_MONTH_2Y_RE = re.compile(r"^\d{1,2}[-/](0?[1-9]|1[0-2])[-/](\d{2})$")
DAY_MONTH_4Y_RE = re.compile(r"^\d{1,2}[-/](0?[1-9]|1[0-2])[-/]((?:19|20)\d{2})$")
# Dutch month abbreviation + optional separator + 2- or 4-digit year (e.g. jan-24, okt 25, mei2025)
NL_MONTH_RE = re.compile(
    r"^(jan|feb|mrt|mar|apr|mei|jun|jul|aug|sep|okt|oct|nov|dec)[-\s]?(\d{2,4})$",
    re.IGNORECASE,
)
NL_MONTH_MAP = {
    "jan": "01", "feb": "02", "mrt": "03", "mar": "03", "apr": "04",
    "mei": "05", "jun": "06", "jul": "07", "aug": "08", "sep": "09",
    "okt": "10", "oct": "10", "nov": "11", "dec": "12",
}
# Quarter notation: YYYY-Q1 → YYYY-01, Q2 → 04, Q3 → 07, Q4 → 10
QUARTER_RE = re.compile(r"^(\d{4})-Q([1-4])$", re.IGNORECASE)
QUARTER_MONTH_MAP = {"1": "01", "2": "04", "3": "07", "4": "10"}
URL_RE = re.compile(r"^https?://([\w-]+\.)+[\w-]+(\/[\w\-./?%&=#:]*)?$")
# Dutch phone: 06…, area codes (010/020/030/…), 0800/0900, international +31/0031
PHONE_RE = re.compile(r"^(\+31|0031|0)[0-9\s\-\.]{8,13}$")
EMAIL_RE = re.compile(r"^[\w\-.+]+@([\w-]+\.)+[\w-]{2,24}$")
PERSONAL_EMAIL_RE = re.compile(r"^[^@]*\.[^@]*@")

URL_FIELDS = ["website", "url", "process_index_url", "publiccode"]
GROUP_FIELDS = ["lawful_basis_grouping", "impacttoetsen_grouping", "source_data_grouping"]

FIELDNAMES = [
    "lars", "organisation", "name", "state", "create_dt",
    "field", "invalid_value", "suggested_value",
]


# ---------------------------------------------------------------------------
# Shared fix/validate helpers
# ---------------------------------------------------------------------------

def try_fix_date(v: str) -> str | None:
    """Return YYYY-MM or None. Handles all patterns listed in the module docstring."""
    clean = v.strip()
    # Existing: MM-YYYY, MM-YY (unambiguous), YYYY/M, YYYY
    m = SWAPPED_DATE_RE.match(clean)
    if m:
        return f"{m.group(2)}-{m.group(1).zfill(2)}"
    m = SWAPPED_DATE_2Y_RE.match(clean)
    if m:
        return f"20{m.group(2)}-{m.group(1).zfill(2)}"
    m = CORRECT_ORDER_RE.match(clean)
    if m:
        return f"{m.group(1)}-{m.group(2).zfill(2)}"
    if YEAR_ONLY_RE.match(clean):
        return f"{clean}-01"
    # 6-digit no-separator: YYYYMM then MMYYYY then DDMMYY (checked in this order)
    m = YYYYMM_RE.match(clean)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = MMYYYY_RE.match(clean)
    if m:
        return f"{m.group(2)}-{m.group(1)}"
    m = DDMMYY_RE.match(clean)
    if m:
        return f"20{m.group(3)}-{m.group(2)}"
    # 7-digit DMMYYYY (e.g. 1012019)
    m = DMMYYYY_RE.match(clean)
    if m:
        return f"{m.group(2)}-{m.group(1)}"
    # Day-first with separators: D-M-YYYY then D-M-YY
    m = DAY_MONTH_4Y_RE.match(clean)
    if m:
        return f"{m.group(2)}-{m.group(1).zfill(2)}"
    m = DAY_MONTH_2Y_RE.match(clean)
    if m:
        return f"20{m.group(2)}-{m.group(1).zfill(2)}"
    # Dutch month abbreviation + year (e.g. jan-24, okt 25, mei2025)
    m = NL_MONTH_RE.match(clean)
    if m:
        month_num = NL_MONTH_MAP.get(m.group(1).lower())
        year_str = m.group(2)
        if month_num:
            if len(year_str) == 2:
                return f"20{year_str}-{month_num}"
            if len(year_str) == 4:
                return f"{year_str}-{month_num}"
    # Quarter notation: YYYY-Q1 → YYYY-01, Q2 → 04, Q3 → 07, Q4 → 10
    m = QUARTER_RE.match(clean)
    if m:
        return f"{m.group(1)}-{QUARTER_MONTH_MAP[m.group(2)]}"
    return None


def try_fix_url(v: str) -> str | None:
    """www.x → https://www.x. None if not fixable."""
    clean = v.strip()
    if re.match(r"^www\.", clean):
        return f"https://{clean}"
    return None


def is_valid_url(v: str) -> bool:
    return bool(URL_RE.match(v.strip()))


def is_valid_contact(v: str) -> bool:
    clean = v.strip()
    if is_valid_url(clean):
        return True
    if PHONE_RE.match(clean):
        return True
    if EMAIL_RE.match(clean) and not PERSONAL_EMAIL_RE.match(clean):
        return True
    return False


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _write_xlsx(rows: list[dict], path: str) -> None:
    """Write rows to .xlsx with all cells as text to prevent Excel auto-conversion."""
    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None

    ws.append(FIELDNAMES)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for row in rows:
        ws.append([str(row.get(f, "")) for f in FIELDNAMES])

    ws.freeze_panes = "A2"
    wb.save(path)


def _write_report(rows: list[dict], output: str | None) -> None:
    if output:
        import os
        base = os.path.splitext(output)[0]
        _write_xlsx(rows, f"{base}.xlsx")
        with open(f"{base}.csv", "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(rows)
    else:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        writer = csv.DictWriter(sys.stdout, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def _latest_versions_for_language(db, language: Language) -> list[AlgoritmeVersion]:
    subq = (
        select(
            AlgoritmeVersion.algoritme_id,
            func.max(AlgoritmeVersion.create_dt).label("max_dt"),
        )
        .where(AlgoritmeVersion.language == language)
        .group_by(AlgoritmeVersion.algoritme_id)
        .subquery()
    )
    stmt = (
        select(AlgoritmeVersion)
        .join(
            subq,
            and_(
                AlgoritmeVersion.algoritme_id == subq.c.algoritme_id,
                AlgoritmeVersion.create_dt == subq.c.max_dt,
            ),
        )
        .where(AlgoritmeVersion.language == language)
        .options(joinedload(AlgoritmeVersion.algoritme))
    )
    return list(db.scalars(stmt).all())


# ---------------------------------------------------------------------------
# Field inspection
# ---------------------------------------------------------------------------

def _invalid_fields(v: AlgoritmeVersion, check_type: str) -> list[dict]:
    """Return a list of invalid field dicts for a single version."""
    lars = v.lars or ""
    org = v.organization or ""
    name = v.name or ""
    state = str(v.state) if v.state else ""
    create_dt = v.create_dt
    dt_str = create_dt.strftime("%Y-%m-%d %H:%M") if create_dt else ""

    rows = []

    def _row(field: str, value: str, suggested: str | None) -> dict:
        return {
            "lars": lars, "organisation": org, "name": name,
            "state": state, "create_dt": dt_str,
            "field": field, "invalid_value": value,
            "suggested_value": suggested or "",
        }

    if check_type in ("all", "dates"):
        for attr in ("begin_date", "end_date"):
            val: str | None = getattr(v, attr)
            if val and not DATE_RE.match(val):
                rows.append(_row(attr, val, try_fix_date(val)))

    if check_type in ("all", "urls"):
        for attr in URL_FIELDS:
            val = getattr(v, attr)
            if val and not URL_RE.match(val.strip()):
                rows.append(_row(attr, val, try_fix_url(val)))

        if v.contact_email and not is_valid_contact(v.contact_email):
            rows.append(_row("contact_email", v.contact_email, None))

        for group_attr in GROUP_FIELDS:
            group_value = getattr(v, group_attr)
            if not group_value:
                continue
            for i, item in enumerate(group_value):
                link = item.get("link") if isinstance(item, dict) else getattr(item, "link", None)
                if link and not is_valid_url(link):
                    rows.append(_row(f"{group_attr}[{i}].link", link, try_fix_url(link)))

    return rows


# ---------------------------------------------------------------------------
# Apply logic
# ---------------------------------------------------------------------------

def _apply_fixes(v: AlgoritmeVersion, check_type: str) -> tuple[int, list[dict]]:
    """Apply all auto-fixable fields on v in-place. Returns (fixed_count, remaining_rows)."""
    lars = v.lars or ""
    org = v.organization or ""
    fixed = 0
    remaining = []

    if check_type in ("all", "dates"):
        for attr in ("begin_date", "end_date"):
            val: str | None = getattr(v, attr)
            if val and not DATE_RE.match(val):
                suggestion = try_fix_date(val)
                if suggestion:
                    print(f"[FIX] {lars} | {org} | {attr}: {val!r} → {suggestion!r}")
                    setattr(v, attr, suggestion)
                    fixed += 1
                else:
                    remaining.append({"lars": lars, "organisation": org, "field": attr, "invalid_value": val})

    if check_type in ("all", "urls"):
        for attr in URL_FIELDS:
            val = getattr(v, attr)
            if val and not URL_RE.match(val.strip()):
                suggestion = try_fix_url(val)
                if suggestion and URL_RE.match(suggestion):
                    print(f"[FIX] {lars} | {org} | {attr}: {val!r} → {suggestion!r}")
                    setattr(v, attr, suggestion)
                    fixed += 1
                else:
                    remaining.append({"lars": lars, "organisation": org, "field": attr, "invalid_value": val})

        if v.contact_email and not is_valid_contact(v.contact_email):
            remaining.append({"lars": lars, "organisation": org, "field": "contact_email", "invalid_value": v.contact_email})

        for group_attr in GROUP_FIELDS:
            group_value = getattr(v, group_attr)
            if not group_value:
                continue
            new_rows = list(group_value)
            group_changed = False
            for i, item in enumerate(new_rows):
                link = item.get("link") if isinstance(item, dict) else getattr(item, "link", None)
                if not link or URL_RE.match(link):
                    continue
                suggestion = try_fix_url(link)
                if suggestion and URL_RE.match(suggestion):
                    print(f"[FIX] {lars} | {org} | {group_attr}[{i}].link: {link!r} → {suggestion!r}")
                    new_rows[i] = {**item, "link": suggestion} if isinstance(item, dict) else item
                    fixed += 1
                    group_changed = True
                else:
                    remaining.append({"lars": lars, "organisation": org, "field": f"{group_attr}[{i}].link", "invalid_value": link})
            if group_changed:
                setattr(v, group_attr, new_rows)

    return fixed, remaining


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--type",
        choices=["all", "dates", "urls"],
        default="all",
        help="Which field types to check (default: all)",
    )
    parser.add_argument(
        "--output",
        metavar="BASENAME",
        help="Dry-run only: write BASENAME.xlsx + BASENAME.csv instead of stdout",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write auto-fixes to the database (default: dry-run)",
    )
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    db = SessionLocal()
    _min_dt = datetime.min.replace(tzinfo=timezone.utc)

    if args.apply:
        # Fix mode: apply in-place
        all_versions: list[AlgoritmeVersion] = []
        for lang in Language:
            all_versions.extend(_latest_versions_for_language(db, lang))

        total_fixed = 0
        all_remaining: list[dict] = []

        for v in all_versions:
            fixed, remaining = _apply_fixes(v, args.type)
            if fixed:
                db.add(v)
                total_fixed += fixed
            all_remaining.extend(remaining)

        db.commit()
        print(f"\n✓ {total_fixed} field(s) updated in database.")

        if all_remaining:
            print(f"\n{len(all_remaining)} field(s) still need manual correction:")
            for r in all_remaining:
                print(f"  {r['lars']} | {r['organisation']} | {r['field']}: {r['invalid_value']!r}")

    else:
        # Dry-run mode: report NLD only (dates/URLs are language-independent)
        nld_versions = _latest_versions_for_language(db, Language.NLD)
        nld_versions = sorted(
            nld_versions,
            key=lambda v: (int(v.lars) if v.lars else 0, v.create_dt or _min_dt),
        )

        report_rows: list[dict] = []
        for v in nld_versions:
            report_rows.extend(_invalid_fields(v, args.type))

        _write_report(report_rows, args.output)

    db.close()


if __name__ == "__main__":
    main()
