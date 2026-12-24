from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    provider: str = "fireworks"
    model: str = "accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast"
    reasoning_effort: str | None = "none"
    max_tokens: int = 200

    width: int = 1280
    height: int = 720
    model_width: int = 768
    jpeg_quality: int = 70
    change_threshold: float = 0.02  # mean abs difference of 32x32 gray thumbnails, 0 to 1

    stt_url: str = "wss://streaming.assemblyai.com/v3/ws"
    stt_model: str = "assemblyai-stt-3-7-realtime-agent"
    stt_mode: str = "min_latency"
    flush_ms: int = 150  # silence before we ask the recognizer for its text
    endpoint_ms: int = 450  # silence that ends the turn, doubled after words such as no, and, the
    min_turn_silence_ms: int = 600
    max_turn_silence_ms: int = 1300
    chunk_ms: int = 50

    min_spec_words: int = 3
    speculation: bool = True
    coords: bool = False  # ablation: raw coordinates instead of element ids
    image: str = "fallback"  # always, never, or fallback: only when no element label is in the transcript
    max_steps: int = 8
    settle_ms: int = 250  # longest wait for the page to react before a follow-up inference

    headless: bool = False
    trace_dir: Path = field(default_factory=lambda: ROOT / "traces")

    @property
    def model_height(self) -> int:
        return round(self.height * self.model_width / self.width)
