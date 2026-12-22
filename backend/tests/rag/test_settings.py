import pytest
from pydantic import SecretStr

from app.core.settings import Bigo, Rag

@pytest.mark.critical
def test_rag_defaults_are_the_tuned_values():
    # enable_chatbot en rag_debug staan hier bewust niet bij: dat zijn schakelaars
    # per omgeving, die een .env terecht overschrijft. Vastleggen dat ze uit
    # staan laat de suite omvallen zodra iemand de assistent lokaal aanzet.
    rag = Rag()
    assert rag.top_k == 16
    assert rag.candidate_pool == 20
    assert rag.max_distance == pytest.approx(0.55)
    assert rag.chunk_size == 1000
    assert rag.chunk_overlap == 200

@pytest.mark.critical
def test_enable_chatbot_reads_the_environment(monkeypatch):
    monkeypatch.setenv("ENABLE_CHATBOT", "True")
    assert Rag().enable_chatbot is True

@pytest.mark.critical
def test_bigo_defaults_are_the_tuned_values():
    bigo = Bigo(_env_file=None)
    assert bigo.embedding_model == "text-embedding-3-small"
    assert bigo.llm_model == "gemma-4-26b-charlotte"
    assert bigo.llm_fallback_models == "gemma-4-31b-stackit"
    assert bigo.bigo_client_id == ""
    assert isinstance(bigo.bigo_client_secret, SecretStr)
    assert bigo.bigo_client_secret.get_secret_value() == ""

