"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip() or "gemini-2.0-flash"
    mock_llm: bool = os.getenv("MOCK_LLM", "false").strip().lower() in {"1", "true", "yes"}
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./voltkart.db")
    auth_secret: str = os.getenv("AUTH_SECRET", "voltkart-shopassist-demo-secret-change-in-prod")
    high_value_order_threshold: float = float(os.getenv("HIGH_VALUE_ORDER_THRESHOLD", "1500.0"))
    negative_sentiment_threshold: float = float(os.getenv("NEGATIVE_SENTIMENT_THRESHOLD", "-0.45"))
    frustration_turn_threshold: int = int(os.getenv("FRUSTRATION_TURN_THRESHOLD", "3"))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))

    @property
    def use_mock_llm(self) -> bool:
        return self.mock_llm or not bool(self.gemini_api_key)


settings = Settings()
