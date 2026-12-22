import enum
from typing import TypedDict

from pydantic import BaseModel

# Backward-compatibility re-exports — do not remove until all callers updated
from app.domain.enums import Language, OperationEnum, OrgType  # noqa: F401


class Message(BaseModel):
    detail: str


class PreviewUrl(BaseModel):
    url: str


class RelationWithMinistry(enum.StrEnum):
    algemene_zaken = "Algemene Zaken"
    asiel_en_migratie = "Asiel en Migratie"
    binnenlandse_zaken_en_koninkrijksrelaties = "Binnenlandse Zaken en Koninkrijksrelaties"
    buitenlandse_zaken = "Buitenlandse Zaken"
    defensie = "Defensie"
    economische_zaken = "Economische Zaken"
    financiën = "Financiën"
    infrastructuur_en_waterstaat = "Infrastructuur en Waterstaat"
    justitie_en_veiligheid = "Justitie en Veiligheid"
    klimaat_en_groene_groei = "Klimaat en Groene Groei"
    landbouw_visserij_voedselzekerheid_en_natuur = "Landbouw, Visserij, Voedselzekerheid en Natuur"
    onderwijs_cultuur_en_wetenschap = "Onderwijs, Cultuur en Wetenschap"
    sociale_zaken_en_werkgelegenheid = "Sociale Zaken en Werkgelegenheid"
    volksgezondheid_welzijn_en_sport = "Volksgezondheid, Welzijn en Sport"
    volkshuisvesting_en_ruimtelijke_ordening = "Volkshuisvesting en Ruimtelijke Ordening"


class ImpacttoetsenGrouping(TypedDict):
    title: str
    link: str | None


class SourceDataGrouping(TypedDict):
    title: str
    link: str


class LawfulBasisGrouping(TypedDict):
    title: str
    link: str


class ImpactAssessments(enum.StrEnum):
    DPIA = "Data Protection Impact Assessment (DPIA)"
    IAMA = "Impact Assessment Mensenrechten en Algoritmes (IAMA)"
    FRIA = "Fundamental Rights Impact Assessment (FRIA)"
    AIIA = "AI Impact Assessment (AIIA)"
    FRAIA = "Fundamentele Rechten en Algoritme Impact Assessment (FRAIA)"
    DEDA = "De Ethische Data Assistant (DEDA)"
    UTHIEK = "Utrecht Uthiek Assessment"
    TOETSINGKADER = "Toetsingskader Algemene Rekenkamer"
    Z_INSPECTION = "Z-Inspection"
    ETHISCHE_BIJSLUITER = "De Ethische Bijsluiter"
    QUICKSCAN = "Privacy Quickscan"
    PRESCAN_DPIA = "Pre-scan DPIA"
    BIA = "Business Impact Analyse (BIA)"
    EIA = "Ethische Impact Assessment (EIA)"
    ICO_WIZARD = "Inkoopeisen Cybersecurity Overheid Wizard (ICO Wizard)"
    IRAM = "Information Risk Analysis Method (IRAM)"
    PRIVACY_CHECKLIST = "Privacy checklist"
    QUICKSCAN_ETHIEK = "Quickscan ethiek"
    RISICOCLASSIFICATIE = "Risicoclassificatie"
    OTHER = "Overig"
    NONE = "Geen"


standard_impact_assessment_titles = [
    ImpactAssessments.DPIA,
    ImpactAssessments.IAMA,
    ImpactAssessments.FRIA,
    ImpactAssessments.AIIA,
    ImpactAssessments.FRAIA,
    ImpactAssessments.DEDA,
    ImpactAssessments.UTHIEK,
    ImpactAssessments.TOETSINGKADER,
    ImpactAssessments.Z_INSPECTION,
    ImpactAssessments.ETHISCHE_BIJSLUITER,
    ImpactAssessments.QUICKSCAN,
    ImpactAssessments.PRESCAN_DPIA,
    ImpactAssessments.BIA,
    ImpactAssessments.EIA,
    ImpactAssessments.ICO_WIZARD,
    ImpactAssessments.IRAM,
    ImpactAssessments.PRIVACY_CHECKLIST,
    ImpactAssessments.QUICKSCAN_ETHIEK,
    ImpactAssessments.RISICOCLASSIFICATIE,
]

standard_impact_assessment_titles_mapping = {
    Language.NLD: {
        ImpactAssessments.DPIA: "Data Protection Impact Assessment (DPIA)",
        ImpactAssessments.IAMA: "Impact Assessment Mensenrechten en Algoritmes (IAMA)",
        ImpactAssessments.FRIA: "Fundamental Rights Impact Assessment (FRIA)",
        ImpactAssessments.AIIA: "AI Impact Assessment (AIIA)",
        ImpactAssessments.FRAIA: "Fundamentele Rechten en Algoritme Impact Assessment (FRAIA)",
        ImpactAssessments.DEDA: "De Ethische Data Assistant (DEDA)",
        ImpactAssessments.UTHIEK: "Utrecht Uthiek Assessment",
        ImpactAssessments.TOETSINGKADER: "Toetsingskader Algemene Rekenkamer",
        ImpactAssessments.Z_INSPECTION: "Z-Inspection",
        ImpactAssessments.ETHISCHE_BIJSLUITER: "De Ethische Bijsluiter",
        ImpactAssessments.QUICKSCAN: "Privacy Quickscan",
        ImpactAssessments.PRESCAN_DPIA: "Pre-scan DPIA",
        ImpactAssessments.BIA: "Business Impact Analyse (BIA)",
        ImpactAssessments.EIA: "Ethische Impact Assessment (EIA)",
        ImpactAssessments.ICO_WIZARD: "Inkoopeisen Cybersecurity Overheid Wizard (ICO Wizard)",
        ImpactAssessments.IRAM: "Information Risk Analysis Method (IRAM)",
        ImpactAssessments.PRIVACY_CHECKLIST: "Privacy checklist",
        ImpactAssessments.QUICKSCAN_ETHIEK: "Quickscan ethiek",
        ImpactAssessments.RISICOCLASSIFICATIE: "Risicoclassificatie",
        ImpactAssessments.OTHER: "Overig",
        ImpactAssessments.NONE: "Geen",
    },
}

reverse_impact_assessment_titles_mapping = {
    lang: {label: enum_key for enum_key, label in mapping.items()}
    for lang, mapping in standard_impact_assessment_titles_mapping.items()
}


class SortOption(enum.StrEnum):
    sort_name = "sort_name"
    sort_number = "sort_number"


class SortOrder(enum.StrEnum):
    asc = "asc"
    desc = "desc"


class PreComputedValues(enum.StrEnum):
    highlighted_algorithms = "highlighted_algorithms"


class OrganisationCluster(enum.StrEnum):
    Name = "name"
    Total = "Total"
    KD = "KD"
    Agency = "Agentschap"
    UTO = "UTO"
    BOO = "BOO"
    Overig = "Overig"
    OrgId = "org_id"
    DisplayName = "display_name"
