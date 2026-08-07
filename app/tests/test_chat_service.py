import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(
        encoding="utf-8",
        errors="replace"
    )

from app.services.chat_service import ChatService

chat = ChatService()

question = "How do I import students?"

answer = chat.ask(question)

print("\n")
print("=" * 60)
print("QUESTION")
print("=" * 60)
print(question)

print("\n")
print("=" * 60)
print("ANSWER")
print("=" * 60)
print(answer)