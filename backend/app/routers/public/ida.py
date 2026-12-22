import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from app.core.settings import PLACEHOLDER_SENTINEL, Bigo, Rag, Settings
from app.public_rate_limiter import public_limiter
from app.schemas.ida import (
    IdaConfigOut,
    IdaConversationDetail,
    IdaMessageUpdate,
    IdaStreamRequest,
    IdaTitleOut,
    IdaTitleRequest,
    IdaUserOut,
)
from app.services.rag.chat import stream_answer
from app.services.rag.ida_bridge import (
    WELCOME_MESSAGE,
    link_citations,
    to_ida_sse,
)
from app.services.rag.titles import suggest_title
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(responses={404: {"description": "Not found"}})

_UNAVAILABLE_DETAIL = "De assistent is op dit moment niet beschikbaar. De website werkt gewoon."


def _assistant_available() -> bool:
    client_id = Bigo().bigo_client_id
    return bool(Rag().enable_chatbot and client_id and client_id != PLACEHOLDER_SENTINEL)


def _require_chatbot_enabled() -> None:
    if not _assistant_available():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=_UNAVAILABLE_DETAIL
        )


async def _opened(frames: AsyncIterator[str]) -> AsyncIterator[str]:
    """Stuurt meteen een leeg SSE-commentaar, vóór de planner. Anders gaat er
    tot de eerste antwoorddelta niets over de lijn, en een proxy die de headers
    vasthoudt tot er inhoud is, houdt de widget zo lang op "nog niet verstuurd":
    de vraag blijft dan in het invoerveld staan. Een SSE-lezer negeert commentaar."""
    yield ": \n\n"
    async for frame in frames:
        yield frame


@router.post("/messages/stream")
@public_limiter.limit("50/minute")
async def stream_message_directly(request: Request, body: IdaStreamRequest) -> StreamingResponse:
    """Vraag en antwoord in één request. De vorige opzet moest de vraag tussen
    twee requests parkeren omdat EventSource geen body kan sturen; die rij in de
    database is precies wat hier verdwijnt."""
    _require_chatbot_enabled()
    history = [turn.model_dump() for turn in body.history]
    return StreamingResponse(
        _opened(to_ida_sse(link_citations(stream_answer(body.content, history)))),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/title", response_model=IdaTitleOut)
@public_limiter.limit("50/minute")
async def conversation_title(request: Request, body: IdaTitleRequest) -> IdaTitleOut:
    """De server bewaart geen gesprekken: de widget stuurt de eerste vraag en bewaart de
    titel zelf. Zonder titel blijft de eerste vraag in de zijbalk staan."""
    _require_chatbot_enabled()
    return IdaTitleOut(title=await suggest_title(body.content))


@router.get("/config/", response_model=IdaConfigOut)
def get_config() -> IdaConfigOut:
    return IdaConfigOut(
        keycloak_url="",
        keycloak_realm="",
        keycloak_client_id="",
        max_input_length=1000,
        max_conversations_per_user=200,
        assistant_available=_assistant_available(),
        welcome_message=WELCOME_MESSAGE,
        version=Settings().app_version,
        model=Bigo().llm_model,
    )


@router.get("/user/me", response_model=IdaUserOut)
def current_user() -> IdaUserOut:
    # De assistent is anoniem: er is geen account. De widget vraagt dit alleen
    # op om een naam in de zijbalk te tonen, en een 404 laat daar een foutdialoog
    # over de chat verschijnen.
    return IdaUserOut(
        id=uuid.UUID(int=0),
        name="Bezoeker",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


# De widget vraagt deze routes nog op: hij toont een gesprekkenlijst en haalt een
# gesprek op bij het openen. Sinds het gesprek in de browser staat is er niets
# meer op te halen, maar een 404 laat in de widget een foutdialoog over de chat
# verschijnen. Ze antwoorden daarom leeg in plaats van te verdwijnen.
@router.get("/conversations/", response_model=list[IdaConversationDetail])
def list_conversations() -> list[IdaConversationDetail]:
    return []


@router.get("/conversations/{conversation_id}", response_model=IdaConversationDetail)
def get_conversation(conversation_id: uuid.UUID) -> IdaConversationDetail:
    now = datetime.now(UTC)
    return IdaConversationDetail(
        id=conversation_id, title=None, created_at=now, updated_at=now, messages=[]
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: uuid.UUID) -> None:
    # Wissen doet de widget zelf, in localStorage.
    return None


@router.delete("/conversations/", status_code=status.HTTP_204_NO_CONTENT)
def delete_all_conversations() -> None:
    return None


@router.patch("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_message(message_id: uuid.UUID, body: IdaMessageUpdate) -> None:
    return None
