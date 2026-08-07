from app.embeddings.embedding_service import EmbeddingService


def main():

    embedding_service = EmbeddingService()

    text = "How do I import students?"

    embedding = embedding_service.generate_embedding(text)

    print("\n" + "=" * 60)
    print("EMBEDDING GENERATED SUCCESSFULLY")
    print("=" * 60)

    print(f"\nVector Length : {len(embedding)}")

    print("\nFirst 10 Values:\n")

    print(embedding[:10])


if __name__ == "__main__":
    main()