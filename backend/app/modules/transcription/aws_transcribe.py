import json
import logging
import urllib.request
from typing import Any

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings
from app.modules.transcription.provider import TranscriptionSnapshot, TranscriptItem

logger = logging.getLogger(__name__)


def _timestamp_ms(raw: Any) -> int | None:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return round(value * 1000)


def parse_transcript_items(items: list[dict[str, Any]]) -> tuple[TranscriptItem, ...]:
    parsed: list[TranscriptItem] = []
    for item in items:
        content = item.get("alternatives", [{}])[0].get("content", "")
        if item.get("type") == "punctuation":
            if parsed and content:
                previous = parsed[-1]
                parsed[-1] = TranscriptItem(
                    previous.text + content, previous.start_ms, previous.end_ms
                )
            continue
        start_ms = _timestamp_ms(item.get("start_time"))
        end_ms = _timestamp_ms(item.get("end_time"))
        if not content or start_ms is None or end_ms is None or end_ms <= start_ms:
            logger.info("Skipping transcript item without valid timestamps")
            continue
        parsed.append(TranscriptItem(content, start_ms, end_ms))
    return tuple(parsed)


class AwsTranscribeProvider:
    def __init__(self, client: Any | None = None, fetch_json=None):
        settings = get_settings()
        self.client = client or boto3.client("transcribe", region_name=settings.aws_region)
        self.bucket_name = settings.s3_bucket_name
        self.region = settings.aws_region
        self.fetch_json = fetch_json or self._fetch_json

    @staticmethod
    def _fetch_json(uri: str) -> dict[str, Any]:
        with urllib.request.urlopen(uri, timeout=30) as response:
            return json.loads(response.read())

    def start(self, job_name: str, media_uri: str, language_code: str) -> TranscriptionSnapshot:
        try:
            self.client.start_transcription_job(
                TranscriptionJobName=job_name,
                LanguageCode=language_code,
                Media={"MediaFileUri": media_uri},
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConflictException":
                raise
            # Deterministic naming makes this an idempotent replay. get() returns
            # the existing AWS job state rather than starting another job.
        return self.get(job_name)

    def get(self, job_name: str) -> TranscriptionSnapshot:
        response = self.client.get_transcription_job(TranscriptionJobName=job_name)
        job = response["TranscriptionJob"]
        status = job["TranscriptionJobStatus"]
        reason = job.get("FailureReason")
        transcript_uri = None
        items: tuple[TranscriptItem, ...] = ()
        if status == "COMPLETED":
            transcript_uri = job.get("Transcript", {}).get("TranscriptFileUri")
            if transcript_uri:
                body = self.fetch_json(transcript_uri)
                results = body.get("results", {})
                items = parse_transcript_items(results.get("items", []))
        return TranscriptionSnapshot(job_name, status, reason, transcript_uri, items)

    def media_uri(self, key: str) -> str:
        if not self.bucket_name:
            raise ValueError("S3_BUCKET_NAME is not configured")
        return f"s3://{self.bucket_name}/{key}"
