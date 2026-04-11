"""
AI coach chat service.

CoachChat manages per-user conversation history and drives the Gemini API.

Pure helpers (_extract_tickers, _generate_followups) are defined at module
level so they can be unit-tested without environment variables.  All Gemini
and config imports are lazy (inside CoachChat.chat).
"""
import re
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel

from services.sector_mapping import SECTOR_MAP  # pure import — no config dep

# ---------------------------------------------------------------------------
# Output model
# ---------------------------------------------------------------------------

class CoachResponse(BaseModel):
    response: str
    context_used: list[str]
    suggested_followups: list[str]
    tickers_mentioned: list[str]


# ---------------------------------------------------------------------------
# Pure helpers (testable without DB / env vars)
# ---------------------------------------------------------------------------

_CASHTAG_RE = re.compile(r"\$([A-Z]{1,5})\b")
_UPPER_WORD_RE = re.compile(r"\b([A-Z]{2,5})\b")
_KNOWN_TICKERS: set[str] = set(SECTOR_MAP.keys())

_MAX_HISTORY = 20

_SYSTEM_PROMPT_TEMPLATE = """You are the Intelitrade AI Coach — a knowledgeable, concise financial assistant embedded in a portfolio dashboard.

YOUR ROLE:
- Help users understand how current news and social media sentiment affects their specific portfolio
- Explain sentiment scores, impact estimates, and hedging suggestions in plain language
- Provide actionable insights based on the data, not generic financial advice
- Be direct and specific — reference actual tickers, scores, and headlines from the context
- When suggesting actions, always note that these are data-driven observations, not financial advice

YOUR CONTEXT (real-time data from the user's dashboard):
{formatted_context}

GUIDELINES:
- Keep responses under 200 words unless the user asks for detail
- Reference specific data points: "Your NVDA position has 5 bearish signals averaging 78/100"
- When asked about a ticker, check if it's in the portfolio and reference the position size
- If asked about something outside your context, say so rather than guessing
- End with 1-2 specific follow-up suggestions when appropriate
- Never fabricate data — only reference what's in the context above
- Add a brief disclaimer on actionable suggestions: "This is based on sentiment analysis, not financial advice."
"""


def _extract_tickers(text: str, extra_known: Optional[set[str]] = None) -> list[str]:
    """
    Return ticker symbols found in *text*.
    Matches $AAPL cashtag format and plain uppercase words that are in the
    known ticker set.
    """
    all_known = _KNOWN_TICKERS | (extra_known or set())
    found: set[str] = set()
    for m in _CASHTAG_RE.finditer(text):
        found.add(m.group(1))
    for m in _UPPER_WORD_RE.finditer(text):
        if m.group(1) in all_known:
            found.add(m.group(1))
    return sorted(found)


def _generate_followups(response_text: str, tickers_mentioned: list[str]) -> list[str]:
    """
    Generate up to 3 contextual follow-up questions based on the response.
    This is a pure function — no I/O.
    """
    lower = response_text.lower()
    followups: list[str] = []

    # 1. Bearish / risk → hedging question for first mentioned ticker
    if tickers_mentioned and any(
        w in lower for w in ["bearish", "risk", "decline", "drop", "reduce", "hedge"]
    ):
        followups.append(f"What hedging options do I have for {tickers_mentioned[0]}?")

    # 2. Impact / exposure → detailed breakdown
    if any(w in lower for w in ["impact", "estimated", "exposure", "at risk", "loss"]):
        followups.append("Show me the full impact breakdown")

    # 3. Ensure at least one portfolio-specific question
    if len(followups) < 2:
        followups.append("Which of my positions has the most risk right now?")

    # 4. Fill to 3 with a sensible general question
    if len(followups) < 3:
        if "overview" in lower or "portfolio" in lower:
            followups.append("Give me a market sentiment overview")
        elif tickers_mentioned and len(tickers_mentioned) > 1:
            followups.append(f"Tell me more about the {tickers_mentioned[1]} signals")
        elif tickers_mentioned:
            followups.append(f"Tell me more about the {tickers_mentioned[0]} signals")
        else:
            followups.append("What are the top opportunities in my portfolio today?")

    return followups[:3]


def _context_sections_used(formatted_context: str) -> list[str]:
    """Return list of section headers present in the formatted context string."""
    sections = []
    for marker in ["PORTFOLIO", "RECENT ALERTS", "RELEVANT NEWS",
                   "SENTIMENT OVERVIEW", "PORTFOLIO IMPACT", "HEDGING SUGGESTIONS"]:
        if f"### {marker}" in formatted_context:
            sections.append(marker.title())
    return sections


# ---------------------------------------------------------------------------
# Chat session manager
# ---------------------------------------------------------------------------

class CoachChat:
    """
    Manages per-user conversation history and drives Gemini for the coach.

    History is stored as a list of dicts:
        {"role": "user" | "model", "content": str, "timestamp": str}

    The Gemini API receives only role+content; timestamps are for the REST
    history endpoint.
    """

    def __init__(self) -> None:
        self._histories: dict[str, list[dict]] = {}

    # ------------------------------------------------------------------
    # History management (pure — no I/O, fully testable)
    # ------------------------------------------------------------------

    def add_message(self, user_id: str, role: str, content: str) -> None:
        if user_id not in self._histories:
            self._histories[user_id] = []
        self._histories[user_id].append({
            "role": role,
            "content": content,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        # Trim oldest messages when history exceeds _MAX_HISTORY
        if len(self._histories[user_id]) > _MAX_HISTORY:
            self._histories[user_id] = self._histories[user_id][-_MAX_HISTORY:]

    def get_history(self, user_id: str) -> list[dict]:
        return list(self._histories.get(user_id, []))

    def clear(self, user_id: str) -> None:
        self._histories.pop(user_id, None)

    def _gemini_history(self, user_id: str) -> list[dict]:
        """Return conversation in Gemini content format (omit timestamps)."""
        return [
            {"role": msg["role"], "parts": [{"text": msg["content"]}]}
            for msg in self._histories.get(user_id, [])
        ]

    # ------------------------------------------------------------------
    # Main chat method
    # ------------------------------------------------------------------

    async def chat(self, db, user_id: str, message: str) -> CoachResponse:  # type: ignore[type-arg]
        """
        Process a user message, call Gemini with assembled context, and return
        a CoachResponse.  All config / Gemini imports are lazy.
        """
        import google.generativeai as genai
        from config import settings
        from services.coach.retriever import retrieve_context, format_context_for_prompt

        genai.configure(api_key=settings.GEMINI_API_KEY)

        # 1. Retrieve live context from the database
        ctx = await retrieve_context(db, user_id, message)
        formatted_context = format_context_for_prompt(ctx)

        # 2. Build system prompt with injected context
        system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(formatted_context=formatted_context)

        # 3. Build Gemini content list: history + new user message
        history_contents = self._gemini_history(user_id)
        new_content = {"role": "user", "parts": [{"text": message}]}
        all_contents = history_contents + [new_content]

        # 4. Call Gemini
        model = genai.GenerativeModel(
            model_name="gemini-2.0-flash",
            system_instruction=system_prompt,
        )
        generation_config = genai.GenerationConfig(temperature=0.3)

        try:
            gemini_response = await model.generate_content_async(
                all_contents,
                generation_config=generation_config,
            )
            reply_text = gemini_response.text
        except Exception as exc:
            reply_text = (
                "I'm having trouble connecting to the AI backend right now. "
                f"Please try again in a moment. (Error: {exc})"
            )

        # 5. Extract tickers mentioned in the reply
        tickers_mentioned = _extract_tickers(reply_text)

        # 6. Generate follow-up suggestions
        followups = _generate_followups(reply_text, tickers_mentioned)

        # 7. Determine which context sections were used
        context_used = _context_sections_used(formatted_context)

        # 8. Update history (user message + model reply)
        self.add_message(user_id, "user", message)
        self.add_message(user_id, "model", reply_text)

        return CoachResponse(
            response=reply_text,
            context_used=context_used,
            suggested_followups=followups,
            tickers_mentioned=tickers_mentioned,
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

coach_chat = CoachChat()
