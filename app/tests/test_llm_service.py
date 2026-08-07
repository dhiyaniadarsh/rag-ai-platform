import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(
        encoding="utf-8",
        errors="replace"
    )

from app.services.llm_service import LLMService

service = LLMService()

prompt = """
Say only one word.

Hello
"""

answer = service.generate_response(prompt)

print("\n")
print("=" * 60)
print("LLM RESPONSE")
print("=" * 60)

print(answer)