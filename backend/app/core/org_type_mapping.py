from app.schemas.misc import Language, OrgType

org_type_mapping: dict[Language, dict[OrgType, str]] = {
    Language.NLD: {
        OrgType.adviescollege: "Adviescollege",
        OrgType.agentschap: "Agentschap",
        OrgType.brandweer: "Brandweer",
        OrgType.caribisch_openbaar_lichaam: "Caribisch openbaar lichaam",
        OrgType.gemeenschappelijke_regeling: "Gemeenschappelijke regeling",
        OrgType.gemeente: "Gemeente",
        OrgType.grensoverschrijdend_gemeenschappelijke_regeling: "Grensoverschrijdende gemeenschappelijke regeling",
        OrgType.grensoverschrijdend_regionaal_samenwerkingsorgaan: (
            "Grensoverschrijdend regionaal samenwerkingsorgaan"
        ),
        OrgType.hoog_college_van_staat: "Hoog College van Staat",
        OrgType.inspectie: "Inspectie",
        OrgType.interdepartementale_commissie: "Interdepartementale commissie",
        OrgType.kabinet_van_de_koning: "Kabinet van de Koning",
        OrgType.koepelorganisatie: "Koepelorganisatie",
        OrgType.ministerie: "Ministerie",
        OrgType.omgevingsdienst: "Omgevingsdienst",
        OrgType.openbaar_lichaam_voor_beroep_en_bedrijf: "Openbaar lichaam voor beroep en bedrijf",
        OrgType.organisatie_met_overheidsbemoeienis: "Organisatie met overheidsbemoeienis",
        OrgType.organisatieonderdeel: "Organisatieonderdeel",
        OrgType.politie: "Politie",
        OrgType.provinciale_rekenkamer: "Provinciale rekenkamer",
        OrgType.provincie: "Provincie",
        OrgType.rechtspraak: "Rechtspraak",
        OrgType.regionaal_samenwerkingsorgaan: "Regionaal samenwerkingsorgaan",
        OrgType.veiligheidsregio: "Regionaal samenwerkingsorgaan",
        OrgType.waterschap: "Waterschap",
        OrgType.zelfstandig_bestuursorgaan: "Zelfstandig bestuursorgaan",
        OrgType.overig: "Overig",
        OrgType.nationaal_overig: "Overig",
    },
}

# Reverse mapping: Dutch NLD label → OrgType enum value.
# Built from the NLD side of org_type_mapping; used to convert roo_type values back to OrgType.
roo_type_to_orgtype: dict[str, OrgType] = {
    nld_label: orgtype
    for orgtype, nld_label in org_type_mapping[Language.NLD].items()
    if orgtype not in (OrgType.overig, OrgType.nationaal_overig)
}


def get_orgtype_from_roo_type(roo_type: str | None) -> OrgType:
    """Convert a roo_type VARCHAR value to an OrgType enum value.

    - NULL → OrgType.overig
    - Compound values (e.g. "Agentschap;Inspectie") → primary type (before first ";")
    - Unknown labels → OrgType.overig
    """
    if roo_type is None:
        return OrgType.overig
    primary = roo_type.split(";")[0].strip()
    return roo_type_to_orgtype.get(primary, OrgType.overig)


def get_orgtypes_from_roo_type(roo_type: str | None) -> list[OrgType]:
    """Returns all OrgType values for a (potentially compound) roo_type.

    - "Agentschap;Inspectie" → [OrgType.agentschap, OrgType.inspectie]
    - "Agentschap"           → [OrgType.agentschap]
    - None                   → [OrgType.overig]
    """
    if roo_type is None:
        return [OrgType.overig]
    parts = [p.strip() for p in roo_type.split(";")]
    return [get_orgtype_from_roo_type(p) for p in parts]
