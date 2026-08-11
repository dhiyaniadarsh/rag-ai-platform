import sys


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(
        encoding="utf-8",
        errors="replace"
    )


from app.services.chat_service import ChatService


chat = ChatService()


question = "How do I import students?"


# -----------------------------------
# Ask question
# -----------------------------------

result = chat.ask(
    question
)


# -----------------------------------
# Print answer
# -----------------------------------

print("\n")
print("=" * 60)
print("QUESTION")
print("=" * 60)

print(question)


print("\n")
print("=" * 60)
print("ANSWER")
print("=" * 60)

print(result.answer)


# -----------------------------------
# Print sources
# -----------------------------------

print("\n")
print("=" * 60)
print("SOURCES")
print("=" * 60)


if not result.sources:

    print("No sources retrieved.")

else:

    for index, source in enumerate(
        result.sources,
        start=1
    ):

        if not source:
            continue

        print(
            f"Source #{index} : "
            f"{source.get('source', 'Unknown')}"
        )

        print(
            f"Chunk Index   : "
            f"{source.get('chunk_index', 'Unknown')}"
        )

        if source.get("page") is not None:

            print(
                f"Page          : "
                f"{source['page']}"
            )

        print("-" * 60)