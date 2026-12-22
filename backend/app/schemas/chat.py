from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, field_validator


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


# Te veel geschiedenis wordt ingekort, nooit geweigerd: met een 422 loopt de
# bezoeker vast, want elke volgende vraag stuurt dezelfde mee. Deze grenzen
# begrenzen de kosten; het contextvenster bewaakt chat.fit_history.
MAX_TURNS = 20
_MAX_TURN_CHARS = 10_000
_MAX_HISTORY_CHARS = 100_000


def newest_turns(turns: object) -> object:
    return turns[-MAX_TURNS:] if isinstance(turns, list) else turns


def _newest_within_limits(turns: list[ChatTurn]) -> list[ChatTurn]:
    kept: list[ChatTurn] = []
    room = _MAX_HISTORY_CHARS
    for turn in reversed(turns):
        content = turn.content[:_MAX_TURN_CHARS].strip()
        if not content:
            continue
        room -= len(content)
        if room < 0:
            break
        kept.append(turn.model_copy(update={"content": content}))
    return kept[::-1]


History = Annotated[
    list[ChatTurn], BeforeValidator(newest_turns), AfterValidator(_newest_within_limits)
]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: History = Field(default_factory=list)

    @field_validator("message")
    @classmethod
    def message_is_not_only_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be empty")
        return value.strip()
