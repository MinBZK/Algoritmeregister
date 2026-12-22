from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from app.core.settings import Bigo, Rag
from app.public_rate_limiter import public_limiter
from app.schemas.chat import ChatRequest
from app.services.rag.chat import stream_answer

router = APIRouter(responses={404: {"description": "Not found"}})


@router.post("/chat")
@public_limiter.limit("10/minute")
async def post_chat(request: Request, body: ChatRequest) -> StreamingResponse:
    if not Rag().enable_chatbot or not Bigo().bigo_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="De assistent is op dit moment niet beschikbaar.",
        )

    history = [turn.model_dump() for turn in body.history]
    return StreamingResponse(
        stream_answer(body.message, history),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
