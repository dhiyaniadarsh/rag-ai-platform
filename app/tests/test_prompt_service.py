import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(
        encoding="utf-8",
        errors="replace"
    )

from app.services.prompt_service import PromptService

service = PromptService()

context = """
Step 15: Go to Programme Settings.

Step 16: Open Import Students.

Step 17: Click Import Student.
"""

question = "How do I import students?"

prompt = service.build_prompt(
    question=question,
    context=context
)

print("\n")
print("=" * 60)
print("GENERATED PROMPT")
print("=" * 60)

print(prompt)