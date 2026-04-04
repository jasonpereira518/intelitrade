import os
from dotenv import load_dotenv
from datasets import load_dataset
from pydantic import BaseModel
import google.generativeai as genai

# 1. Load environment variables and configure Gemini
load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# 2. Define the exact structure we want the LLM to return
class NewsAnalysis(BaseModel):
    score: int
    justification: str

def get_article_data():
    """Pulls a single sample article from the Hugging Face dataset."""
    print("Loading dataset from Hugging Face...")
    dataset = load_dataset("ashraq/financial-news-articles", split="train", streaming=True)
    first_article = next(iter(dataset))
    return first_article

def score_article(title: str, text: str) -> NewsAnalysis:
    """Feeds the article to Gemini and forces a structured JSON response."""
    
    system_instruction = """
    You are a quantitative trading analyst evaluating market news. 
    Analyze the provided financial news article and score its significance to the broader stock market or the specific company mentioned on a scale of 1 to 10.
    
    Grading Scale:
    1-3: Routine news, dividend announcements, standard PR. Minor to zero price impact.
    4-7: Earnings reports, executive changes, product launches. Moderate price impact.
    8-10: Surprise bankruptcies, massive fraud, unexpected Fed rate changes, catastrophic supply chain failures. Extreme price impact.
    
    Provide the integer score and a single-sentence justification for your score.
    """

    user_prompt = f"Headline: {title}\n\nArticle Text: {text}"

    print("Sending article to Gemini for scoring...")
    
    # Initialize the model with the system instructions
    # We use gemini-1.5-flash as it is extremely fast and highly cost-effective for bulk processing
    model = genai.GenerativeModel(
        model_name="gemini-1.5-flash",
        system_instruction=system_instruction
    )

    # Force the output to match our Pydantic schema exactly
    response = model.generate_content(
        user_prompt,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
            response_schema=NewsAnalysis,
            temperature=0.1, # Low temperature for more consistent, analytical scoring
        ),
    )

    # Gemini returns a JSON string, so we parse it back into our Pydantic object
    return NewsAnalysis.model_validate_json(response.text)

if __name__ == "__main__":
    # Fetch the data
    article = get_article_data()
    
    print("-" * 50)
    print(f"HEADLINE: {article['title']}")
    print(f"PUBLISHED: {article['published_date']}")
    print("-" * 50)
    
    # Score the data
    analysis = score_article(article['title'], article['text'])
    
    # Output the results
    print("\n✅ ANALYSIS COMPLETE")
    print(f"SIGNIFICANCE SCORE: {analysis.score} / 10")
    print(f"JUSTIFICATION:      {analysis.justification}")