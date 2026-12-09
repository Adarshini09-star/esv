import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv(".env")

api_key = os.getenv("GROQ_API_KEY")
model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

print("API key configured:", bool(api_key))
print("Model:", model)

try:
    client = Groq(api_key=api_key, timeout=30, max_retries=0)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "Reply with the word TEST."}],
        temperature=0.2,
        max_completion_tokens=900
    )
    print("Success:", response.choices[0].message.content)

except Exception as error:
    print("Error type:", type(error).__name__)
    print("Status code:", getattr(error, "status_code", None))
    print("Error message:", str(error)[:1000])
