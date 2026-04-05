"""
X/Twitter API v2 client.

All public methods return empty / zero values when TWITTER_BEARER_TOKEN is
not configured, matching the graceful-degradation pattern used in newsapi.py.
"""
import logging
from datetime import datetime, timezone

import httpx
import google.generativeai as genai
from pydantic import BaseModel

from config import settings

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://api.twitter.com/2/tweets/search/recent"
_DEFAULT_QUERY = (
    "(stock OR $SPY OR $QQQ OR earnings OR fed OR SEC) lang:en -is:retweet"
)
_REPLY_SENTIMENT_PROMPT = (
    "Analyze the sentiment of these social media replies about a financial topic. "
    "Return a single float from -1.0 (extremely bearish/negative) to 1.0 "
    "(extremely bullish/positive). Consider the overall tone, not individual replies."
)


class _CommentSentiment(BaseModel):
    comment_sentiment: float


class TwitterClient:
    def __init__(self) -> None:
        self.bearer_token: str | None = settings.TWITTER_BEARER_TOKEN
        if not self.bearer_token:
            logger.warning(
                "TWITTER_BEARER_TOKEN not set — Twitter/X ingestion disabled"
            )

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.bearer_token}"}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def search_recent_posts(
        self,
        query: str = _DEFAULT_QUERY,
        max_results: int = 50,
    ) -> list[dict]:
        """
        Search recent tweets matching the financial query.
        Returns a list of normalised post dicts.
        """
        if not self.bearer_token:
            return []

        params = {
            "query": query,
            "max_results": min(max(10, max_results), 100),
            "tweet.fields": "public_metrics,created_at,author_id,conversation_id",
            "user.fields": "username,public_metrics",
            "expansions": "author_id",
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    _SEARCH_URL, headers=self._headers, params=params
                )
                if resp.status_code == 429:
                    logger.warning("Twitter rate limit hit — returning partial results")
                    return []
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.error(f"Twitter search failed: {exc}")
            return []

        # Build user lookup: user_id → {username, followers}
        users: dict[str, dict] = {}
        for user in data.get("includes", {}).get("users", []):
            users[user["id"]] = {
                "username": user.get("username", "unknown"),
                "followers": (user.get("public_metrics") or {}).get(
                    "followers_count", 0
                ),
            }

        posts: list[dict] = []
        for tweet in data.get("data", []):
            metrics = tweet.get("public_metrics") or {}
            author_id = tweet.get("author_id", "")
            user_info = users.get(author_id, {"username": "unknown", "followers": 0})

            try:
                created = datetime.fromisoformat(
                    tweet["created_at"].replace("Z", "+00:00")
                )
            except Exception:
                created = datetime.now(timezone.utc)

            posts.append(
                {
                    "post_id": tweet["id"],
                    "author_handle": user_info["username"],
                    "author_followers": user_info["followers"],
                    "content": tweet.get("text", ""),
                    "likes": metrics.get("like_count", 0),
                    "reposts": metrics.get("retweet_count", 0),
                    "replies": metrics.get("reply_count", 0),
                    "views": metrics.get("impression_count"),
                    "created_at": created,
                    "conversation_id": tweet.get("conversation_id", tweet["id"]),
                }
            )

        logger.info(f"Twitter: fetched {len(posts)} posts")
        return posts

    async def get_reply_sentiments(
        self,
        conversation_id: str,
        max_replies: int = 20,
    ) -> float:
        """
        Fetch replies to a tweet and batch-score their sentiment with Gemini.
        Returns a float in [-1.0, 1.0], or 0.0 on any failure.
        """
        if not self.bearer_token:
            return 0.0

        params = {
            "query": f"conversation_id:{conversation_id} -is:retweet",
            "max_results": min(max(10, max_replies), 100),
            "tweet.fields": "text",
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    _SEARCH_URL, headers=self._headers, params=params
                )
                if resp.status_code == 429:
                    logger.warning("Twitter rate limit hit fetching replies")
                    return 0.0
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.error(f"Failed to fetch replies for {conversation_id}: {exc}")
            return 0.0

        reply_texts = [t.get("text", "") for t in data.get("data", []) if t.get("text")]
        if not reply_texts:
            return 0.0

        combined = "\n---\n".join(reply_texts[:max_replies])

        try:
            genai.configure(api_key=settings.GEMINI_API_KEY)
            model = genai.GenerativeModel(
                model_name="gemini-2.0-flash",
                system_instruction=_REPLY_SENTIMENT_PROMPT,
            )
            response = await model.generate_content_async(
                f"Replies:\n{combined}",
                generation_config=genai.GenerationConfig(
                    response_mime_type="application/json",
                    response_schema=_CommentSentiment,
                    temperature=0.1,
                ),
            )
            result = _CommentSentiment.model_validate_json(response.text)
            return max(-1.0, min(1.0, result.comment_sentiment))
        except Exception as exc:
            logger.error(f"Reply sentiment analysis failed: {exc}")
            return 0.0


# Module-level singleton — imported by processor.py
twitter_client = TwitterClient()
