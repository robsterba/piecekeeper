from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.deps import current_user
from app.modules.auth.models import User
from app.modules.url_ingest import service
from app.modules.url_ingest.schemas import UrlLookupIn, UrlLookupOut

router = APIRouter(prefix="/url", tags=["url-lookup"])


@router.post(
    "/lookup",
    response_model=UrlLookupOut,
    summary="Fetch a store product page and extract puzzle details (add-by-URL prefill)",
)
async def lookup_url(
    body: UrlLookupIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> UrlLookupOut:
    """Add-by-URL (build brief): the user pastes a link, we fetch that one
    page, extract what we can, and prefill the add form. A miss is a normal
    outcome — bot-walled marketplaces are expected — and never blocks manual
    entry. A store-published GTIN composes with the barcode pipeline, so a
    catalog/community match rides along exactly like a scan."""
    try:
        return await service.lookup_url(session, user.id, body.url)
    except service.UnsafeUrlError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except service.RateLimitedError:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many link lookups — wait a minute and try again",
        ) from None
