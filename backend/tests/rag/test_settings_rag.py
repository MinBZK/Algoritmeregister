import pytest

from app.core.settings import Rag


@pytest.mark.critical
def test_entity_thresholds_have_the_spec_defaults():
    settings = Rag()
    assert settings.planner_timeout_s == pytest.approx(5.0)
    assert settings.entity_top_k == 5
    assert settings.entity_max_distance == pytest.approx(0.35)
    assert settings.entity_ambiguity_gap == pytest.approx(0.05)
