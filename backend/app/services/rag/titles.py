import asyncio
import re

from app.core.settings import Bigo, Rag
from app.infrastructure.llm.bigo_client import get_bigo_client
from app.utils.logger import get_logger

logger = get_logger(__name__)

_MAX_TOKENS = 24
_MAX_CHARS = 50
_MAX_WORDS = 6
# GPT-NL volgt voor deze taak voorbeelden in chatbeurten, geen opdracht: met een opdracht
# 2 van 111 goede titels, met deze beurten 98 van 110 (evals/README.md, "Titels van
# gesprekken"). De soorten vragen staan erin omdat het model er anders een antwoord op
# verzon.
_EXAMPLES = [
    ("Hoeveel algoritmes heeft Gemeente Zwolle?", "Aantal algoritmes Gemeente Zwolle"),
    ("Is de scanauto van Gemeente Leeuwarden eerlijk?", "Eerlijkheid scanauto Leeuwarden"),
    ("Wat wordt het weer in Utrecht?", "Het weer in Utrecht"),
    ("Hallo!", "Begroeting"),
    ("Wat doet het algoritme Parkeercontrole van Gemeente Oss?", "Parkeercontrole Gemeente Oss"),
    ("Wat zegt het Algoritmekader over transparantie?", "Transparantie in het Algoritmekader"),
    ("Hoe pas ik een publicatie in het register aan?", "Publicatie aanpassen"),
    ("Moet een gemeente een DPIA doen voor een chatbot?", "DPIA voor een chatbot"),
    (
        "Welke technische en organisatorische maatregelen moet een gemeente nemen voordat ze "
        "een algoritme voor fraudeopsporing in gebruik neemt?",
        "Maatregelen fraude-algoritme",
    ),
    (
        "Wat is de rol van de functionaris gegevensbescherming bij de ontwikkeling van een "
        "algoritme?",
        "Rol functionaris gegevensbescherming",
    ),
    (
        "Voor welke medewerkers van een waterschap is de handreiking over algoritmes bedoeld?",
        "Doelgroep handreiking algoritmes",
    ),
    (
        "Hoe richt je bij een provincie een proces in waarmee fouten in een algoritme snel "
        "worden opgelost?",
        "Proces fouten in algoritme",
    ),
    (
        "Klopt het dat alle gemeenten hun algoritmes voor 2030 moeten publiceren?",
        "Publicatieplicht gemeenten",
    ),
    ("Welk ministerie gebruikt de meeste chatbots?", "Ministerie met meeste chatbots"),
    ("Wat kun jij allemaal?", "Mogelijkheden assistent"),
    ("Bedankt voor de hulp!", "Bedankje"),
]
_EXAMPLE_TURNS = [
    turn
    for question, title in _EXAMPLES
    for turn in (
        {"role": "user", "content": question},
        {"role": "assistant", "content": title},
    )
]
_PREFIX_RE = re.compile(r"^titel:\s*", re.I)
_PLAIN_TEXT_RE = re.compile(r"[\w\s:'\u2019,-]+")
# Een titel noemt een onderwerp en doet geen uitspraak: "RNI Gezichtsscan is discriminerend"
# of "Gemeente Utrecht heeft 1 algoritme" mag nooit in de zijbalk staan.
_CLAIM_RE = re.compile(
    r"\b(is|zijn|was|waren|heeft|hebben|had|wordt|worden|werd|kan|kunnen|moet|moeten|mag|mogen"
    r"|gebruikt|gebruiken|bevat|geldt|ja|nee|niet|geen)\b",
    re.I,
)
_NUMBER_RE = re.compile(r"\d+")


def usable_title(raw: str, question: str) -> str | None:
    first_line = next((line.strip() for line in raw.splitlines() if line.strip()), "")
    title = _PREFIX_RE.sub("", first_line).strip("\"'“”*. ")
    if not title or len(title) > _MAX_CHARS or len(title.split()) > _MAX_WORDS:
        return None
    if not _PLAIN_TEXT_RE.fullmatch(title) or _CLAIM_RE.search(title):
        return None
    if set(_NUMBER_RE.findall(title)) - set(_NUMBER_RE.findall(question)):
        return None
    return title


async def suggest_title(question: str) -> str | None:
    """None laat de eerste vraag als titel staan, zoals de widget die al toont."""
    messages = [*_EXAMPLE_TURNS, {"role": "user", "content": question}]
    budget = Rag().title_timeout_s
    try:
        raw = await asyncio.wait_for(
            get_bigo_client().chat(Bigo().title_model, messages, _MAX_TOKENS, 0, budget_s=budget),
            timeout=budget,
        )
    except Exception:
        logger.warning("Titel niet beschikbaar", exc_info=True)
        return None
    return usable_title(raw, question)
