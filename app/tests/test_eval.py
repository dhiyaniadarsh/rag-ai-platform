from eval.run_eval import _page_or_section_matches, _parser, _source_matches, calculate_metrics


def test_source_match_accepts_same_filename_and_case_insensitively():
    assert _source_matches("manuals/HR_Policy.PDF", "hr_policy.pdf")


def test_page_or_section_match_supports_page_ranges_and_sections():
    assert _page_or_section_matches({"page_start": 4, "page_end": 6}, "5")
    assert _page_or_section_matches({"section": "Payroll > Pay-Roll Setup"}, "pay-roll setup")


def test_metrics_use_only_answerable_questions_with_expected_labels_for_hits():
    rows = [
        {
            "answerable": True, "expected_source": "guide.pdf", "expected_page_or_section": "2",
            "source_hit": True, "location_hit": True, "returned_context": True, "latency_ms": 20,
        },
        {
            "answerable": True, "expected_source": "guide.pdf", "expected_page_or_section": "3",
            "source_hit": False, "location_hit": False, "returned_context": False, "latency_ms": 40,
        },
        {
            "answerable": False, "expected_source": "", "expected_page_or_section": "",
            "source_hit": False, "location_hit": False, "returned_context": True, "latency_ms": 30,
        },
        {"skipped": True, "answerable": False},
    ]

    metrics = calculate_metrics(rows)

    assert metrics["hit_at_k"] == 0.5
    assert metrics["source_only_hit_rate"] == 0.5
    assert metrics["false_no_answer_rate"] == 0.5
    assert metrics["wrong_answer_rate_unanswerable"] == 1.0
    assert metrics["avg_retrieval_latency_ms"] == 30.0
    assert metrics["skipped_count"] == 1


def test_eval_parser_can_force_hybrid_on_or_off():
    parser = _parser()

    assert parser.parse_args(["--hybrid"]).hybrid_enabled is True
    assert parser.parse_args(["--no-hybrid"]).hybrid_enabled is False
    assert parser.parse_args([]).hybrid_enabled is None
