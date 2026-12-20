from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class TranscriptItem:
    text: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class TranscriptionSnapshot:
    job_name: str
    status: str
    failure_reason: str | None = None
    transcript_uri: str | None = None
    items: tuple[TranscriptItem, ...] = ()


class TranscriptionProvider(Protocol):
    def start(self, job_name: str, media_uri: str, language_code: str) -> TranscriptionSnapshot: ...

    def get(self, job_name: str) -> TranscriptionSnapshot: ...
