"""K-123 (4. oturum): the expected values are committed before the code (K-46).

Until the ingest and persistence change lands, these cases are expected to fail; ``strict``
makes an unexpected pass fail too. The next commit removes this file.
"""

import pytest

PENDING_K123 = {
    "test_analysis_matches_expected[T-55-guide_then_t39]",
    "test_ingest_matches_expected[T-11-two_uploads]",
    "test_ingest_matches_expected[T-55-guide_then_t39]",
    "test_ingest_matches_expected[T-55-t39_then_guide]",
    "test_save_and_load_gives_the_same_result[T-11-two_uploads]",
    "test_save_and_load_gives_the_same_result[T-55-guide_then_t39]",
    "test_save_and_load_gives_the_same_result[T-55-t39_then_guide]",
    "test_findings_match_expected[T-55-guide_then_t39]",
    "test_layers_and_csv_agree_for_every_fixture[T-11-two_uploads]",
    "test_layers_and_csv_agree_for_every_fixture[T-55-guide_then_t39]",
    "test_layers_and_csv_agree_for_every_fixture[T-55-t39_then_guide]",
}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if item.name in PENDING_K123:
            item.add_marker(
                pytest.mark.xfail(strict=True, reason="K-123: kod bir sonraki commit'te")
            )
