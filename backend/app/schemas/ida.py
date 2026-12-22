from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.chat import History, newest_turns
from app.services.rag.ida_bridge import history_for_prompt


class IdaConversationDetail(BaseModel):
    id: UUID
    title: str | None = None
    created_at: datetime
    updated_at: datetime
    messages: list = Field(default_factory=list)


class IdaStreamRequest(BaseModel):
    """Vraag plus de beurten die de browser bewaart. De server bewaart zelf
    niets meer, dus dit is de enige context die er is."""

    content: str = Field(min_length=1, max_length=1000)
    history: History = Field(default_factory=list)

    # De widget bewaart een antwoord zoals hij het toonde, met links en
    # bronnenlijst. De limieten van History gelden voor wat het model krijgt;
    # tegen de opgemaakte tekst gemeten gaf na twee, drie vragen elke vraag 422.
    @field_validator("history", mode="before")
    @classmethod
    def strip_widget_additions(cls, turns: object) -> object:
        turns = newest_turns(turns)
        if isinstance(turns, list) and all(
            isinstance(turn, dict) and isinstance(turn.get("content"), str) for turn in turns
        ):
            return history_for_prompt(turns)
        return turns


class IdaMessageUpdate(BaseModel):
    content: str


class IdaTitleRequest(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


class IdaTitleOut(BaseModel):
    title: str | None


class IdaConfigOut(BaseModel):
    keycloak_url: str
    keycloak_realm: str
    keycloak_client_id: str
    max_input_length: int
    max_conversations_per_user: int
    # Deze route staat bewust open, ook als de assistent uit staat, zodat een
    # host kan opvragen of het zin heeft de widget te tonen.
    assistant_available: bool
    # De begroeting hoort bij de assistent, niet bij een gesprek: de widget
    # bewaart het gesprek zelf en heeft geen lege beurt nodig om hem te tonen.
    welcome_message: str
    # Zodat een meting van buitenaf vastlegt welke IDA antwoordde.
    version: str
    model: str


class IdaUserOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime
