from pydantic import BaseModel


class BucketOut(BaseModel):
    label: str
    completions: int
    total_active_seconds: int
    total_pieces: int
    pieces_per_minute: float


class StatsSummaryOut(BaseModel):
    completions: int
    total_active_seconds: int
    total_pieces: int
    pieces_per_minute: float
    by_bucket: list[BucketOut]
