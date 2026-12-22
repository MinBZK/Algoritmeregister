import asyncio

from app.core.settings import Bigo
from app.services.rag import indexer
from etl.logger import get_logger

logger = get_logger(__name__)


def main() -> dict[str, dict[str, int]]:
    """Nachtelijke controle van de RAG-index; een volledige herbouw blijft
    `index_rag --all`. Zonder gateway-credential valt er niets te embedden."""
    if not Bigo().bigo_client_id:
        logger.info("RAG index reconcile skipped: no gateway credential")
        return {}
    return asyncio.run(indexer.reconcile())


if __name__ == "__main__":
    main()
