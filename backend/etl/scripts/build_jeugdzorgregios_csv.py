"""One-off build script for the jeugdzorgregio map data.

Produces ``etl/figures/csv/Jeugdzorgregios.csv`` mapping each Dutch municipality
to its jeugdzorgregio. Source of truth is the VNG map page (a Next.js SPA whose
dataset is embedded inline in ``self.__next_f.push([1, "...json..."])``, same
format as the tax-collaboration page). All 342 municipalities belong to a region
(none greyed).

Each region is linked to an organisation via ORG_ID_OVERRIDES (slug -> org_id):
- 9 regions matched to an existing register org (TOOI ``so####`` where available);
- the other 33 regions have no register org and use self-assigned 6-digit org_ids
  created in Alembic migration ``add_jeugdzorgregio_organisations`` — keep
  ORG_ID_OVERRIDES and that migration's NEW_ORGS in lockstep.

Un-greying a region (ROO is the golden standard)
------------------------------------------------------------
The dashboard map greys out (no colour, no interaction) any region whose ``org_id``
is NOT known in ROO — i.e. not present in the ``organisation`` table with
``last_updated_dt_tooi`` set (the ROO/TOOI sync timestamp; see
``OrganisationRepository.get_roo_known_org_ids``). A self-assigned 6-digit org_id is
never in ROO, so its region stays greyed by design.

To make a region interactive once ROO recognises it:
  1. Ensure the org is in ROO and synced into ``organisation`` with a real org_id
     and ``last_updated_dt_tooi`` populated (ROO is the source of truth — nothing
     un-greys until ROO knows the org).
  2. Update its ORG_ID_OVERRIDES entry below to that real org_id (e.g. ``so####``)
     and re-run ``make build-jeugdzorgregios`` to rewrite the CSV.
The map then un-greys it automatically: the join is CSV ``org_id`` -> DB ROO set, so
the CSV must carry the real ROO id, not the placeholder. Updating the database alone
is not enough.

Manual maintenance script (not wired into cron). Run from the repo root::

    make build-jeugdzorgregios
    make build-jeugdzorgregios ARGS="--html /tmp/jeugd.html"
"""

from __future__ import annotations

import argparse
import codecs
import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

import requests

VNG_URL = "https://maps.vng.nl/kaart/jeugdzorgregios/2024"
OUTPUT_CSV = Path("backend/etl/figures/csv/Jeugdzorgregios.csv")

# VNG category slug -> register org_id. so#### = existing TOOI org; 6-digit =
# self-assigned org created in the jeugdzorgregio migration.
ORG_ID_OVERRIDES: dict[str, str] = {
    "Haarlemmermeer": "953809",
    "Midden-Limburg-Oost": "850246",
    "Midden-Limburg-West": "687044",
    "Regio-Achterhoek": "984368",
    "Regio-AlkmaarNoord-Kennemerland": "243972",
    "Regio-Amsterdam-Amstelland": "387594",
    "Regio-Arnhem": "213378",
    "Regio-Drenthe": "299356",
    "Regio-Eemland": "161523",
    "Regio-Flevoland": "775125",
    "Regio-Food-Valley": "so1106",
    "Regio-Friesland": "234935",
    "Regio-Gooi-en-Vechtstreek": "903495",
    "Regio-Groningen": "444047",
    "Regio-Holland-Rijnland": "700996",
    "Regio-IJsselland": "so1066",
    "Regio-Kop-van-Noord-Holland": "879828",
    "Regio-Lekstroom": "445959",
    "Regio-Midden-Brabant": "199116",
    "Regio-Midden-Holland": "so1089",
    "Regio-Midden-IJsselOost-Veluwe": "199854",
    "Regio-Midden-Kennemerland-(-IJmond)": "499784",
    "Regio-Nijmegen": "589903",
    "Regio-Noord-Limburg": "913250",
    "Regio-Noord-Oost-Brabant": "761727",
    "Regio-Noord-Veluwe": "780471",
    "Regio-Rivierenland": "146015",
    "Regio-Twente": "868178",
    "Regio-Utrecht-West": "244681",
    "Regio-West-Brabant-Oost": "376058",
    "Regio-West-Brabant-West": "275133",
    "Regio-West-Friesland": "135689",
    "Regio-Zaanstreek-Waterland": "934260",
    "Regio-Zeeland": "540138",
    "Regio-Zuid-Holland-Zuid": "so0030",
    "Regio-Zuid-Kennemerland": "303218",
    "Regio-Zuid-Limburg": "689106",
    "Regio-Zuid-Oost-Brabant": "453044",
    "Regio-Zuid-Oost-Utrecht": "368928",
    "Stadsregio-Haaglanden": "so1063",
    "Stadsregio-Rijnmond": "so0842",
    "Utrecht-Stad": "57743983",
}


def fetch_html(html_path: str | None) -> str:
    if html_path:
        return Path(html_path).read_text(encoding="utf-8")
    resp = requests.get(VNG_URL, timeout=60)
    resp.raise_for_status()
    return resp.text


def extract_records(html: str) -> list[dict]:
    """Pull municipality records out of the inline Next.js payload."""
    pushes = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html, re.S)
    blob = "".join(
        codecs.decode(p.encode("utf-8"), "unicode_escape", errors="replace") for p in pushes
    )
    records: dict[str, dict] = {}
    pattern = re.compile(
        r'\{"name":"(?P<name>.*?)",'
        r'"code":"(?P<code>\d+)",'
        r'"categories":\[(?P<cats>.*?)\],'
        r'"more_info":(?P<more>null|\{.*?\})\}'
    )
    for m in pattern.finditer(blob):
        code = m.group("code")
        if code in records:
            continue  # payload lists each gemeente twice (legend + map)
        cats = re.findall(r'"(.*?)"', m.group("cats"))
        title = None
        if m.group("more") != "null":
            tm = re.search(r'"title":"Meer informatie over (.*?)"', m.group("more"))
            title = tm.group(1).strip() if tm else None
        records[code] = {"gm": f"GM{code}", "categories": cats, "title": title}
    return list(records.values())


def group_members_and_titles(
    records: list[dict],
) -> tuple[dict[str, list[str]], dict[str, Counter]]:
    """Group municipality codes and their most-common display title per region slug."""
    members: dict[str, list[str]] = defaultdict(list)
    titles: dict[str, Counter] = defaultdict(Counter)
    for rec in records:
        for cat in rec["categories"]:
            members[cat].append(rec["gm"])
            if rec["title"]:
                titles[cat][rec["title"]] += 1
    return members, titles


def display_name(slug: str, titles: dict[str, Counter]) -> str:
    if titles[slug]:
        return titles[slug].most_common(1)[0][0]
    return slug.replace("-", " ")


def build_rows(
    members: dict[str, list[str]], titles: dict[str, Counter]
) -> tuple[list[tuple[str, str, str]], list[str]]:
    """One row per (region, member gemeente); also reports slugs with no org_id."""
    rows: list[tuple[str, str, str]] = []
    unresolved: list[str] = []
    for slug in sorted(members):
        org_id = ORG_ID_OVERRIDES.get(slug, "")
        if not org_id:
            unresolved.append(slug)
        for gm in sorted(members[slug]):
            rows.append((display_name(slug, titles), org_id, gm))
    rows.sort(key=lambda r: (r[0], r[2]))
    return rows, unresolved


def write_csv(output_csv: Path, rows: list[tuple[str, str, str]]) -> None:
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["name", "org_id", "gemeente_identifier"])
        writer.writerows(rows)


def report(members: dict[str, list[str]], rows: list, unresolved: list[str]) -> None:
    print(
        f"Wrote {OUTPUT_CSV} : {len(members)} regions, {len(rows)} membership rows, "
        f"{len(members) - len(unresolved)}/{len(members)} linked to an org_id."
    )
    if unresolved:
        print("Regions without an org_id (add to ORG_ID_OVERRIDES + migration):")
        for slug in unresolved:
            print(f"  - {slug}")


def build() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", help="Path to a saved copy of the VNG page HTML")
    args = parser.parse_args()

    records = extract_records(fetch_html(args.html))
    members, titles = group_members_and_titles(records)
    rows, unresolved = build_rows(members, titles)
    write_csv(OUTPUT_CSV, rows)
    report(members, rows, unresolved)


if __name__ == "__main__":
    build()
