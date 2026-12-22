from fastapi import APIRouter, Depends

import app.services.c3po
from app.core.settings import Settings
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.schemas.c3po import C3poRequest, C3poResults
from app.utils.logger import get_logger

logger = get_logger(__name__)
env_settings = Settings()

router = APIRouter(prefix="/c3po", tags=["C3PO"])


@router.post(
    "/processing-request",
    response_model=C3poResults,
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def post_c3po_request(body: C3poRequest):
    return app.services.c3po.fetch_c3po_results(body)
