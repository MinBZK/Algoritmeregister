import datetime
from enum import StrEnum

from pydantic import BaseModel


class TaskStatus(StrEnum):
    NEW = "new"
    PENDING = "pending"
    FINISHED = "finished"
    ERROR = "error"


class SeverityLevel(StrEnum):
    INFO = "info"
    WARNING = "waarschuwing"
    ERROR = "fout"


class Rule(BaseModel):
    id: int
    rule_code: str
    title: str
    rule_type: str
    description: str
    severity_level: SeverityLevel
    created_at: datetime.datetime


class Task(BaseModel):
    id: int
    processing_request_id: int
    feedback_message: str | None = None
    result: str | list[object] | dict[str, object] | None
    status: TaskStatus
    passed: bool | None = None
    created_at: datetime.datetime
    rule: Rule


class ProcessingRequest(BaseModel):
    id: int
    payload: str
    tasks: list[Task]
    created_at: datetime.datetime
    updated_at: datetime.datetime
