import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

load_dotenv(Path(__file__).resolve().parent / ".env")

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY is missing")

client = genai.Client(api_key=API_KEY)

MODEL = "gemini-3.5-flash-lite"


def generate_ai_response(question):
    response = client.models.generate_content(
        model=MODEL,
        contents=question
    )

    return response.text


if __name__ == "__main__":
    result = generate_ai_response(
        "Introduce yourself briefly as Pandu AI, "
        "a driver monitoring insights assistant."
    )

    print(result)