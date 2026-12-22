"""Domain enums for the Algorithm Register.

Canonical definitions of Language, OperationEnum, and OrgType.
These are the authoritative sources; app.schemas.misc re-exports them
for backward compatibility.
"""

import enum


class Language(enum.Enum):
    NLD = "NLD"


class BrokenLinkSource(enum.StrEnum):
    algoritmeregister = "algoritmeregister"
    algoritmekader = "algoritmekader"


class OperationEnum(enum.StrEnum):
    created = "created"
    new_version = "new_version"
    released = "released"
    published = "published"
    retracted = "retracted"
    rejected = "rejected"
    preview_activated = "preview_activated"
    preview_used = "preview_used"
    preview_timeout = "preview_timeout"
    archived = "archived"
    unarchived = "unarchived"
    expired = "expired"


class OrgType(enum.StrEnum):
    adviescollege = "adviescollege"
    agentschap = "agentschap"
    brandweer = "brandweer"
    caribisch_openbaar_lichaam = "caribisch_openbaar_lichaam"
    gemeenschappelijke_regeling = "gemeenschappelijke_regeling"
    gemeente = "gemeente"
    grensoverschrijdend_gemeenschappelijke_regeling = (
        "grensoverschrijdend_gemeenschappelijke_regeling"
    )
    grensoverschrijdend_regionaal_samenwerkingsorgaan = (
        "grensoverschrijdend_regionaal_samenwerkingsorgaan"
    )
    hoog_college_van_staat = "hoog_college_van_staat"
    inspectie = "inspectie"
    interdepartementale_commissie = "interdepartementale_commissie"
    kabinet_van_de_koning = "kabinet_van_de_koning"
    koepelorganisatie = "koepelorganisatie"
    ministerie = "ministerie"
    omgevingsdienst = "omgevingsdienst"
    openbaar_lichaam_voor_beroep_en_bedrijf = "openbaar_lichaam_voor_beroep_en_bedrijf"
    organisatie_met_overheidsbemoeienis = "organisatie_met_overheidsbemoeienis"
    organisatieonderdeel = "organisatieonderdeel"
    politie = "politie"
    provinciale_rekenkamer = "provinciale_rekenkamer"
    provincie = "provincie"
    regionaal_samenwerkingsverband = "regionaal_samenwerkingsverband"
    rechtspraak = "rechtspraak"
    regionaal_samenwerkingsorgaan = "regionaal_samenwerkingsorgaan"
    veiligheidsregio = "veiligheidsregio"
    waterschap = "waterschap"
    ggdregio = "ggdregio"
    zelfstandig_bestuursorgaan = "zelfstandig_bestuursorgaan"
    # Genuine catch-all: roo_type is NULL or literally "Overig" in the database.
    overig = "overig"
    # Dashboard-specific grouping for the "Overig" column in the landelijke organisaties table.
    # Maps to organisatieonderdeel + politie — national org types that are neither ministerie nor agentschap.
    nationaal_overig = "nationaal_overig"
