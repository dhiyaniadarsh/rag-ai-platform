from app.services.retrieval_service import RetrievalService
from app.services.prompt_service import PromptService


retrieval_service = RetrievalService()
prompt_service = PromptService()


question = "How do I import students?"


# -----------------------------------
# Retrieve context + sources
# -----------------------------------

result = retrieval_service.retrieve_context(
    question
)


# -----------------------------------
# Build prompt
# -----------------------------------

prompt = prompt_service.build_prompt(
    question=question,
    context=result.context,
    sources=result.sources
)


print("\n")
print("=" * 60)
print("GENERATED PROMPT")
print("=" * 60)

print(prompt)