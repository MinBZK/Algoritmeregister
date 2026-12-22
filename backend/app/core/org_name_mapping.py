from app.schemas.misc import Language

org_name_mapping: dict[Language, dict[str, dict[str, str]]] = {
    Language.NLD: {
        "ap": {
            "name": "Autoriteit Persoonsgegevens",
            "code": "autoriteit-persoonsgegevens",
        },
        "buza": {"name": "Ministerie van Buitenlandse Zaken", "code": "ministerie-bz"},
        "bz": {"name": "Ministerie van Buitenlandse Zaken", "code": "ministerie-bz"},
        "bzk": {
            "name": "Ministerie van Binnenlandse Zaken en Koninkrijksrelaties",
            "code": "ministerie-bzk",
        },
        "cbr": {
            "name": "Centraal Bureau Rijvaardigheidsbewijzen",
            "code": "centraal-bureau-rijvaardigheidsbewijzen",
        },
        "cjib": {
            "name": "Centraal Justitieel Incassobureau",
            "code": "centraal-justitieel-incassobureau",
        },
        "ind": {"name": "IND", "code": "ind"},
        "jenv": {
            "name": "Ministerie van Justitie en Veiligheid",
            "code": "ministerie-jenv",
        },
        "kvk": {"name": "Kamer van Koophandel", "code": "kamer-van-koophandel"},
        "minbz": {
            "name": "Ministerie van Buitenlandse Zaken",
            "code": "ministerie-buza",
        },
        "minbzk": {
            "name": "Ministerie van Binnenlandse Zaken en Koninkrijksrelaties",
            "code": "ministerie-bzk",
        },
        "minjenv": {
            "name": "Ministerie van Justitie en Veiligheid",
            "code": "ministerie-jenv",
        },
        "minocw": {
            "name": "Ministerie van Onderwijs, Cultuur en Wetenschap",
            "code": "inspectie-van-het-onderwijs",
        },
        "minvws": {
            "name": "Ministerie van Volksgezondheid, Welzijn en Sport",
            "code": "ministerie-vws",
        },
        "nfi": {
            "name": "Nederlands Forensisch Instituut",
            "code": "nederlands-forensisch-instituut",
        },
        "ocw": {
            "name": "Ministerie van Onderwijs, Cultuur en Wetenschap",
            "code": "inspectie-van-het-onderwijs",
        },
        "rvdk": {
            "name": "Raad voor de Kinderbescherming",
            "code": "raad-kinderbescherming",
        },
        "rvig": {"name": "Rijksdienst voor Identiteitsgegevens", "code": "rvig"},
        "rvo": {
            "name": "Rijksdienst voor Ondernemend Nederland",
            "code": "rijksdienst-voor-ondernemend-nederland",
        },
        "rvr": {
            "name": "Raad voor Rechtsbijstand",
            "code": "raad-voor-de-rechtsbijstand",
        },
        "svb": {"name": "Sociale Verzekeringsbank", "code": "sociale-verzekeringsbank"},
        "szw": {
            "name": "Ministerie van Sociale Zaken en Werkgelegenheid",
            "code": "ministerie-szw",
        },
        "uwv": {
            "name": "Uitvoeringsinstituut Werknemersverzekeringen",
            "code": "uitvoeringsinstituut-werknemersverzekeringen",
        },
        "vws": {
            "name": "Ministerie van Volksgezondheid, Welzijn en Sport",
            "code": "ministerie-vws",
        },
    },
}
