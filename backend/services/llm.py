import asyncio
from pydantic import BaseModel
import google.generativeai as genai

from config import settings

genai.configure(api_key=settings.GEMINI_API_KEY)

_MODEL_NAME = "gemini-2.0-flash"

SYSTEM_INSTRUCTION = """
You are a quantitative trading analyst evaluating market news.
Analyze the provided financial news article and return a structured JSON assessment.

Scoring scale for significance_score (1-10):
  1-3: Routine news, dividend announcements, standard PR. Minor to zero price impact.
  4-7: Earnings reports, executive changes, product launches. Moderate price impact.
  8-10: Surprise bankruptcies, massive fraud, unexpected Fed rate changes,
        catastrophic supply chain failures. Extreme price impact.

Field instructions:
- significance_score: Integer 1-10 per the scale above.
- sentiment_direction: "bullish" if this news would likely cause affected stocks to go UP,
  "bearish" if DOWN, "neutral" if no clear directional impact.
- affected_tickers: Identify specific NYSE/NASDAQ stock tickers directly impacted.
  For broad market events return sector ETFs (SPY, QQQ, XLF, etc.).
  Return an empty list only if no tickers are discernible.
- confidence: Float 0.0-1.0 indicating confidence in this assessment.
  Most articles should fall between 0.3-0.7. Reserve 0.9+ for unmistakably clear signals.
- justification: A single sentence explaining the significance_score.
- key_entities: List of companies, people, and organizations explicitly mentioned.
- event_type: Classify as exactly one of: "earnings", "executive_change", "regulation",
  "macro", "product", "legal", "geopolitical", "other".
"""


class LLMAnalysis(BaseModel):
    significance_score: int
    sentiment_direction: str
    affected_tickers: list[str]
    confidence: float
    justification: str
    key_entities: list[str]
    event_type: str


async def analyze_article(title: str, body: str) -> dict:
    """
    Send a financial article to Gemini and return a structured analysis dict.
    Retries up to 2 times on failure (3 total attempts).
    """
    model = genai.GenerativeModel(
        model_name=_MODEL_NAME,
        system_instruction=SYSTEM_INSTRUCTION,
    )
    prompt = f"Headline: {title}\n\nArticle Text: {body}"
    generation_config = genai.GenerationConfig(
        response_mime_type="application/json",
        response_schema=LLMAnalysis,
        temperature=0.1,
    )

    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = await model.generate_content_async(
                prompt,
                generation_config=generation_config,
            )
            analysis = LLMAnalysis.model_validate_json(response.text)
            return analysis.model_dump()
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                await asyncio.sleep(1)

    raise RuntimeError(
        f"Gemini analysis failed after 3 attempts: {last_error}"
    )
