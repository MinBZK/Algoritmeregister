"""One-off build script for the municipal tax-collaboration map data.

Produces ``etl/figures/csv/Belastingsamenwerkingen.csv`` mapping each Dutch
municipality to its tax collaboration (gemeentelijk samenwerkingsverband
belastingen) and the collaboration to its register ``org_id`` (so####).

Source of truth is the VNG map page, a Next.js SPA whose full dataset is
embedded inline in the HTML (``self.__next_f.push([1, "...json..."])``); there
is no separate API. Each record is a municipality::

    {"name": "Alkmaar", "code": "0361", "categories": ["Cocensus"],
     "more_info": {"href": "...", "title": "Meer informatie over Cocensus"}}

``code`` -> ``GM`` + code matches ``gemeentegrenzen.json`` statcode; an empty
``categories`` means the municipality belongs to no collaboration (greyed out).

Un-greying a collaboration (ROO is the golden standard)
------------------------------------------------------------------
The dashboard map greys out (no colour, no interaction) any collaboration whose
``org_id`` is NOT known in ROO — i.e. not present in the ``organisation`` table with
``last_updated_dt_tooi`` set (the ROO/TOOI sync timestamp; see
``OrganisationRepository.get_roo_known_org_ids``). Self-assigned 6-digit org_ids are
never in ROO, so those collaborations stay greyed by design.

To make a collaboration interactive once ROO recognises it:
  1. Ensure the org is in ROO and synced into ``organisation`` with a real org_id
     and ``last_updated_dt_tooi`` populated (ROO is the source of truth).
  2. Make the CSV carry that real id: either it now matches by name in
     ``Regionale_samenwerkingsorganen.csv`` (auto-resolved on the next run), or add
     /adjust its ORG_ID_OVERRIDES entry to the real ``so####``; then re-run
     ``make build-tax-collaborations``.
The map then un-greys it automatically: the join is CSV ``org_id`` -> DB ROO set, so
the CSV must carry the real ROO id, not the placeholder. Updating the database alone
is not enough.

This is a manual maintenance script, NOT wired into ``etl/cron_job.py``. Re-run
it (and review the output + reconciliation report) when VNG publishes a new
year. Run from the repo root via the Makefile (paths below are repo-root
relative)::

    make build-tax-collaborations
    # or against a saved copy of the page:
    make build-tax-collaborations ARGS="--html /tmp/vng.html"
"""

from __future__ import annotations

import argparse
import codecs
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import requests

VNG_URL = "https://maps.vng.nl/kaart/gemeentelijke_samenwerkingsverbanden_belastingen/2026"
ROO_CSV = Path("backend/misc/Tooi/csv/Regionale_samenwerkingsorganen.csv")
GR_CSV = Path("backend/misc/Tooi/csv/Gemeenschappelijke_regelingen.csv")
GEOJSON = Path("frontend/public/geojson/gemeentegrenzen.json")
OUTPUT_CSV = Path("backend/etl/figures/csv/Belastingsamenwerkingen.csv")

# Slug-keyed overrides for collaborations whose VNG short name does not exactly
# match its official TOOI name (verified against Regionale_samenwerkingsorganen.csv).
# Add an so#### here if a still-unresolved collaboration publishes under a known
# register org; leave absent to render as "not joined" (count 0) on the map.
ORG_ID_OVERRIDES: dict[str, str] = {
    # VNG short name != TOOI official name (ROO so#### codes):
    "Tribuut": "so0860",  # Tribuut belastingsamenwerking
    "Gemeentelijk-Belastingkantoor-Twente": "so0651",  # GR Gemeentelijk Belastingkantoor Twente
    "Gemeenschappelijk-Belastingkantoor-Lococensus-Tricijn": "so0717",  # GBLT
    # Registered as a tax GR under a numeric org_id (not an so#### ROO code),
    # so the ROO-name match can't find them — matched against the organisation table:
    "Belastingen-Bollenstreek": "560061",  # GR Gemeentelijke Belastingen Bollenstreek
    "Gemeentebelastingen-Amstelland": "053402",  # GR Gemeentebelastingen Amstelland
    "Gemeentebelastingen-Kennemerland-Zuid": "543552",  # GR Gemeentebelastingen Kennemerland Zuid 2018
    "Samenwerking-Baarn-Eemnes": "604154",  # GR Gemeentebelastingen Baarn en Eemnes
    "Samenwerking-Huizen-Blaricum-Laren": "592079",  # GR Gemeentebelastingen Huizen, Blaricum en Laren
    "Munitax": "580212",  # Regeling Gemeenschappelijk Belastingkantoor Beuningen
    "Samenwerking-Noardeast-Fryslan-Dantumadiel": "872478",  # Centrumgemeenteregeling Dantumadiel en Leeuwarden
    "Samenwerking-Leeuwarden-Vlieland-Texel": "526128",  # Centrumregeling samenwerking Vlieland, Ameland, …, Texel en Leeuwarden
    "A2-Gemeenten": "so0778",  # Samenwerking A2-gemeenten
    "ABG-gemeenten": "so0854",  # ABG-organisatie
    # Not in TOOI/register → created as organisations with self-assigned 6-digit
    # org_ids in migration f38b193ceaa4 (keep both in sync):
    "Belastingen-Goirle-Hilvarenbeek-Oisterwijk": "339638",
    "Belastingsamenwerking-Overbetuwe-Lingewaard": "644932",
    "Deventer-Olst-Wijhe-Raalte": "197727",
    "DordrechtGBD": "114064",
    "Samenwerking-Alphen-aan-den-Rijn-Kaag-en-Braassem": "658563",
    "Samenwerking-Belastingen-Walcheren-en-Schouwen-Duiveland": "340356",
    "Samenwerking-Drentsche-Aa": "655547",
    "Samenwerking-Ede-en-Rhenen": "993418",
    "Samenwerking-Elburg-Hattem-Heerde-en-Oldebroek": "766008",
    "Samenwerking-Hilversum-Wijdemeren": "118526",
    "Samenwerking-OWO-gemeenten": "572449",
    "Samenwerking-Woerden-Oudewater": "961735",
    "Samenwerking-Zwartewaterland-Staphorst": "184437",
}

# Municipalities VNG omits entirely AND that the TOOI auto-supplement cannot
# reach (the collaboration's TOOI member list is incomplete, or the collaboration
# has no register org_id). Keyed by CBS statcode -> collaboration slug (the VNG
# category). Verified by hand.
GEMEENTE_COLLABORATION_OVERRIDES: dict[str, str] = {
    "GM1979": "Noordelijk-Belastingkantoor",  # Eemsdelta
    "GM1970": "Samenwerking-Noardeast-Fryslan-Dantumadiel",  # Noardeast-Fryslân
}

# Cosmetic display-name overrides for collaborations VNG labels only via a slug
# (no human-readable title) and that have no register/TOOI canonical name.
DISPLAY_NAME_OVERRIDES: dict[str, str] = {
    "DordrechtGBD": "Dordrecht/GBD",
}


def _normalise(name: str) -> str:
    """Lower-case, strip accents and non-alphanumerics for fuzzy name matching."""
    table = {
        "ï": "i",
        "é": "e",
        "è": "e",
        "ë": "e",
        "ê": "e",
        "â": "a",
        "à": "a",
        "å": "a",
        "á": "a",
        "ö": "o",
        "ó": "o",
        "ô": "o",
        "ü": "u",
        "û": "u",
        "ç": "c",
    }
    name = name.lower()
    for src, dst in table.items():
        name = name.replace(src, dst)
    return re.sub(r"[^a-z0-9]", "", name)


def fetch_html(html_path: str | None) -> str:
    if html_path:
        return Path(html_path).read_text(encoding="utf-8")
    resp = requests.get(VNG_URL, timeout=60)
    resp.raise_for_status()
    return resp.text


def extract_records(html: str) -> list[dict]:
    """Pull the municipality records out of the inline Next.js payload."""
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
            continue  # the payload lists each gemeente twice (legend + map)
        cats = re.findall(r'"(.*?)"', m.group("cats"))
        title = None
        if m.group("more") != "null":
            tm = re.search(r'"title":"Meer informatie over (.*?)"', m.group("more"))
            title = tm.group(1).strip() if tm else None
        records[code] = {
            "name": m.group("name").replace("\xa0", " ").strip(),
            "gm": f"GM{code}",
            "categories": cats,
            "title": title,
        }
    return list(records.values())


def load_roo_org_codes() -> dict[str, str]:
    """Map normalised collaboration name -> register org code (so####) from TOOI."""
    mapping: dict[str, str] = {}
    with ROO_CSV.open(encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        fieldnames = reader.fieldnames or []
        code_col = next(c for c in fieldnames if c.strip() == "Organisatiecode")
        name_col = fieldnames[0]
        for row in reader:
            org_code = (row.get(code_col) or "").strip()
            if not org_code:
                continue
            for nm in (row.get(name_col, ""), row.get("Alternatieve naam", "")):
                if nm and nm.strip():
                    mapping.setdefault(_normalise(nm), org_code)
    return mapping


def load_geojson_gemeenten() -> dict[str, str]:
    """statcode (GM####) -> statnaam, for every municipality the dashboard renders."""
    data = json.loads(GEOJSON.read_text(encoding="utf-8"))
    return {f["properties"]["statcode"]: f["properties"]["statnaam"] for f in data["features"]}


def load_tooi_member_to_org(resolved_org_ids: set[str]) -> dict[str, str]:
    """Map normalised gemeente name -> collaboration so#### from TOOI joint
    arrangements, restricted to collaborations we already resolved. Used to fill
    municipalities that VNG omits (e.g. recently-merged ones like Maashorst)."""
    mapping: dict[str, str] = {}
    with GR_CSV.open(encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        fieldnames = reader.fieldnames or []
        deeln_col = next(c for c in fieldnames if "Deelnemende" in c)
        uri_col = next(c for c in fieldnames if "TOOi URI regionaal" in c)
        for row in reader:
            match = re.search(r"so\d+", row.get(uri_col, "") or "")
            if not match or match.group(0) not in resolved_org_ids:
                continue
            org_id = match.group(0)
            for gemeente in re.findall(r"Gemeente ([^,;]+)", row.get(deeln_col, "") or ""):
                mapping.setdefault(_normalise(gemeente), org_id)
    return mapping


def supplement_manual(
    rows: list[tuple[str, str, str]],
    collab_info: dict[str, tuple[str, str]],
) -> list[tuple[str, str, str]]:
    """Add the hand-verified municipality->collaboration corrections in
    GEMEENTE_COLLABORATION_OVERRIDES. Works for collaborations with or without a
    register org_id. Returns the rows added."""
    geo = load_geojson_gemeenten()
    existing = {gm for _, _, gm in rows}
    added: list[tuple[str, str, str]] = []
    for statcode, slug in GEMEENTE_COLLABORATION_OVERRIDES.items():
        if statcode in existing or slug not in collab_info:
            continue
        name, org_id = collab_info[slug]
        rows.append((name, org_id, statcode))
        added.append((geo.get(statcode, statcode), name, statcode))
    return added


def supplement_from_tooi(
    rows: list[tuple[str, str, str]],
    vng_codes: set[str],
    name_by_org_id: dict[str, str],
) -> list[tuple[str, str, str]]:
    """Add municipalities the dashboard knows (geojson) but VNG omits entirely,
    attaching each to its collaboration via TOOI. Returns the rows added."""
    geo = load_geojson_gemeenten()
    member_to_org = load_tooi_member_to_org(set(name_by_org_id))
    added: list[tuple[str, str, str]] = []
    for statcode, statnaam in geo.items():
        if statcode in vng_codes:
            continue  # VNG already knows this gemeente (member or deliberately greyed)
        org_id = member_to_org.get(_normalise(statnaam.split(";")[0]))
        if org_id and org_id in name_by_org_id:
            row = (name_by_org_id[org_id], org_id, statcode)
            rows.append(row)
            added.append((statnaam, name_by_org_id[org_id], statcode))
    return added


def build() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", help="Path to a saved copy of the VNG page HTML")
    args = parser.parse_args()

    records = extract_records(fetch_html(args.html))
    roo = load_roo_org_codes()

    members: dict[str, list[str]] = defaultdict(list)
    titles: dict[str, Counter] = defaultdict(Counter)
    for rec in records:
        for cat in rec["categories"]:
            members[cat].append(rec["gm"])
            if rec["title"]:
                titles[cat][rec["title"]] += 1

    def display_name(slug: str) -> str:
        if slug in DISPLAY_NAME_OVERRIDES:
            return DISPLAY_NAME_OVERRIDES[slug]
        if titles[slug]:
            return titles[slug].most_common(1)[0][0]
        return slug.replace("-", " ")

    rows: list[tuple[str, str, str]] = []
    unresolved: list[tuple[str, int]] = []
    name_by_org_id: dict[str, str] = {}
    collab_info: dict[str, tuple[str, str]] = {}  # slug -> (display name, org_id)
    for slug in sorted(members):
        name = display_name(slug)
        org_id = (
            ORG_ID_OVERRIDES.get(slug)
            or roo.get(_normalise(name))
            or roo.get(_normalise(slug))
            or ""
        )
        collab_info[slug] = (name, org_id)
        if org_id:
            name_by_org_id[org_id] = name
        else:
            unresolved.append((name, len(members[slug])))
        for gm in sorted(members[slug]):
            rows.append((name, org_id, gm))

    # VNG omits recently-merged municipalities; fill them from TOOI, then apply
    # the hand-verified corrections TOOI can't reach.
    vng_codes = {rec["gm"] for rec in records}
    supplemented = supplement_from_tooi(rows, vng_codes, name_by_org_id)
    supplemented += supplement_manual(rows, collab_info)
    rows.sort(key=lambda r: (r[0], r[2]))

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["name", "org_id", "gemeente_identifier"])
        writer.writerows(rows)

    total_gemeenten = len(load_geojson_gemeenten())
    mapped = {gm for _, _, gm in rows}
    print(
        f"Wrote {OUTPUT_CSV} : {len(members)} collaborations, "
        f"{len(rows)} membership rows, {total_gemeenten - len(mapped)} greyed municipalities."
    )
    print(f"org_id resolved: {len(members) - len(unresolved)}/{len(members)}")
    if supplemented:
        print(f"Supplemented {len(supplemented)} municipalities absent from VNG (TOOI + manual):")
        for statnaam, coll, code in sorted(supplemented, key=lambda x: x[1]):
            print(f"  + {statnaam} ({code}) -> {coll}")
    if unresolved:
        print(
            "Unresolved org_id (render as not-joined; add to ORG_ID_OVERRIDES if "
            "they publish under a known register org):"
        )
        for name, n in unresolved:
            print(f"  - {name} ({n} gemeenten)")


if __name__ == "__main__":
    build()
