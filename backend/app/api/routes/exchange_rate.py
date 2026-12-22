from fastapi import APIRouter, Query, Request, Response

from app.core.dependencies import CurrentUser
from app.core.errors import ForbiddenError
from app.core.rate_limit import limiter
from app.models.models import CurrencyEnum
from app.schemas.schemas import ExchangeRateOut
from app.services.exchange_rate import clear_cache, get_exchange_rate

router = APIRouter(prefix="/exchange-rate", tags=["exchange-rate"])


@router.get("/USD", response_model=ExchangeRateOut)
@limiter.limit("10/minute")
async def get_usd_to_idr(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    force_refresh: bool = Query(False),
):
    return await get_exchange_rate("USD", "IDR", force_refresh=force_refresh)


@router.get("/{from_currency}", response_model=ExchangeRateOut)
@limiter.limit("10/minute")
async def get_exchange_rate_route(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    from_currency: CurrencyEnum,
    to_currency: CurrencyEnum = Query(CurrencyEnum.IDR),
    force_refresh: bool = Query(False),
):
    return await get_exchange_rate(
        from_currency.value,
        to_currency.value,
        force_refresh=force_refresh,
    )


@router.post("/clear-cache")
@limiter.limit("5/minute")
async def clear_exchange_cache(
    request: Request,
    response: Response,
    current_user: CurrentUser,
):
    if current_user.username != "admin":
        raise ForbiddenError("Admin only")
    clear_cache()
    return {"message": "Cache cleared"}
