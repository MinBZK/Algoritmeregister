from typing import TypedDict

from app import schemas

_ResponsesEntry = dict[int | str, dict[str, object]]

_JSON_CONTENT_TYPE = "application/json"

default_responses: _ResponsesEntry = {
    401: {"description": "Authentication Error", "model": schemas.Message},
    404: {"description": "Not Found Error", "model": schemas.Message},
    429: {"description": "Too Many Requests Error", "model": schemas.Message},
}

responses: dict[str, _ResponsesEntry] = {
    "get_all": {
        **default_responses,
        200: {
            "content": {_JSON_CONTENT_TYPE: {"schema": {"title": "List of algorithm summaries"}}}
        },
    },
    "get_one": {
        **default_responses,
        200: {
            "content": {
                _JSON_CONTENT_TYPE: {"schema": {"title": "Any of the algorithm standards."}}
            }
        },
    },
    "get_one_published": {
        **default_responses,
        200: {
            "content": {
                _JSON_CONTENT_TYPE: {"schema": {"title": "Any of the algorithm standards."}}
            }
        },
    },
    "post": {**default_responses},
    "put": {**default_responses},
    "delete": {**default_responses},
    "publish": {**default_responses},
    "release": {
        **default_responses,
        409: {"description": "Conflict Error", "model": schemas.Message},
    },
    "preview": {**default_responses},
    "remove": {**default_responses},
    "archive_version": {**default_responses},
    "unarchive_version": {**default_responses},
}


class EndpointText(TypedDict):
    summary: str
    description: str


api_text: dict[str, EndpointText] = {
    "get_all": {
        "summary": "Haal alle beschikbare algoritmes op.",
        "description": "Geeft een samenvatting van de algoritmes terug waar u bewerkingsrechten voor heeft.",
    },
    "get_one": {
        "summary": "Haal de nieuwste versie van één algoritme op.",
        "description": """Verkrijg de nieuwste gegevens van één algoritme. Dit is niet per se gepubliceerd.""",
    },
    "get_one_published": {
        "summary": "Haal de gepubliceerde versie van één algoritme op.",
        "description": "Verkrijg de gepubliceerde versie van één algoritme.",
    },
    "post": {
        "summary": "Maak een nieuw algoritme.",
        "description": "Het aanroepen van dit endpoint creeërt een nieuw algoritme.",
    },
    "put": {
        "summary": "Update een algoritme.",
        "description": "Sla de nieuwe algoritme-informatie op. Hiermee is het nog niet gepubliceerd.",
    },
    "delete": {
        "summary": "Verberg een algoritme.",
        "description": "Verberg een algoritme, zodat deze niet meer publiek toegankelijk is.",
    },
    "publish": {
        "summary": "Publiceer een algoritme.",
        "description": "Publiceer de laatste gegevens van een algoritme, zodat deze publiek toegankelijk zijn.",
    },
    "release": {
        "summary": "Geef een algoritme vrij voor publicatie.",
        "description": "Geef de laatste gegevens van een algoritme vrij, zodat BZK ze kan gaan inspecteren, en "
        "uiteindelijk publiceren.",
    },
    "preview": {
        "summary": "Bekijk een preview van een algoritme.",
        "description": """Krijg een URL waarmee de laatste gegevens van een algoritme kunnen worden bekeken.""",
    },
    "remove": {
        "summary": "Verwijder een algoritme. Alleen beschikbaar voor beheerders.",
        "description": "",
    },
    "archive_version": {
        "summary": "Archiveer een niet-gepubliceerde versie van een algoritme.",
        "description": "Archiveer een gepubliceerde versie van een algoritme.",
    },
    "unarchive_version": {
        "summary": "Maak de archivering van een algoritmeversie ongedaan.",
        "description": "Maak de archivering van een algoritmeversie ongedaan.",
    },
}
