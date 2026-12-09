import json
import os
from dotenv import load_dotenv
from groq import Groq
from backend.ai.api import SYSTEM_PROMPT, build_research_context

load_dotenv(".env")

try:
    context = build_research_context("32")
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "RESEARCH CONTEXT (trusted server-generated data):\n"
                + json.dumps(context, ensure_ascii=False, default=str)
                + "\n\nUSER QUESTION:\n"
                + "Summarize the historical flood record for Bawapuram. Explain the severe-flood rate and clarify whether it predicts future floods."
            ),
        },
    ]

    print("Context size:", len(messages[1]["content"]), "characters")

    client = Groq(
        api_key=os.getenv("GROQ_API_KEY"),
        timeout=30,
        max_retries=0
    )

    response = client.chat.completions.create(
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        messages=messages,
        temperature=0.2,
        max_completion_tokens=3000
    )

    print("SUCCESS")
    print(response.choices[0].message.content)

except Exception as error:
    print("ERROR TYPE:", type(error).__name__)
    print("STATUS CODE:", getattr(error, "status_code", None))
    print("ERROR:", str(error)[:1500])

