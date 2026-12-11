from app.repositories.keyword_index import (
    KeywordIndex,
    identifier_tokens,
    query_tokens,
    rrf_fuse,
)


def _rows():
    return [
        dict(chunk_id="a1", source="RH.docx", file_hash="h1", section="Step 6",
             text="To monitor the progress click on Queue Status"),
        dict(chunk_id="a2", source="RH.docx", file_hash="h1", section="Step 8",
             text="Process Result (Queue) is used for a single student"),
        dict(chunk_id="b1", source="DET.docx", file_hash="h2", section="Configuration",
             text="Rule cannot be deleted if TOTALF is calculated"),
        dict(chunk_id="e1", source="ERR.docx", file_hash="h3", section="Errors",
             text="Error E-4021 appears when the programme term is not mapped"),
    ]


def test_exact_identifiers_and_hyphen_variants_match(tmp_path):
    index = KeywordIndex(tmp_path / "kw.db")
    index.upsert(_rows())
    assert index.search("TOTALF")[0][0] == "b1"
    assert index.search("Error E-4021 kya hai")[0][0] == "e1"
    assert index.search("E 4021")[0][0] == "e1"


def test_out_of_domain_query_returns_nothing(tmp_path):
    index = KeywordIndex(tmp_path / "kw.db")
    index.upsert(_rows())
    assert index.search("How do I issue a book from the library") == []


def test_upsert_replaces_old_text_and_deletes_work(tmp_path):
    index = KeywordIndex(tmp_path / "kw.db")
    index.upsert(_rows())
    index.upsert([dict(chunk_id="a1", source="RH.docx", file_hash="h1",
                       section="Step 6", text="Open Result Dashboard instead")])
    assert index.search("status") == []
    assert index.search("dashboard")[0][0] == "a1"

    index.delete_source("ERR.docx")
    assert index.search("E-4021") == []
    index.delete_file_hash("h2")
    assert index.search("TOTALF") == []
    assert index.count() == 2


def test_identifier_and_query_tokens():
    assert identifier_tokens("Error E-4021 and TOTALF in Programme-Grading, how do I issue a book") == [
        "e-4021", "totalf", "programme-grading",
    ]
    assert "kahan" not in query_tokens("queue status kahan dekhein?")


def test_rrf_rewards_items_present_in_both_lists():
    fused = rrf_fuse([["a", "b", "c"], ["c", "d", "a"]], k=60)
    assert fused["a"] > fused["b"] and fused["c"] > fused["d"]
