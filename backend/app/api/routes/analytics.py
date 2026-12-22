from fastapi import APIRouter, Query, Request, Response

from app.core.dependencies import CurrentUser, DbSession
from app.core.errors import ValidationError
from app.core.rate_limit import analytics_limit
from app.core.time import parse_month
from app.schemas.schemas import (
    CategoryBreakdownOut,
    MonthlySummaryOut,
    NetWorthOut,
    SpendingByAccountOut,
)
from app.services.analytics import (
    category_breakdown,
    monthly_summary,
    net_worth,
    spending_by_account,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/networth", response_model=NetWorthOut)
@analytics_limit
async def get_net_worth(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
):
    return await net_worth(db, current_user.id)


@router.get("/monthly", response_model=list[MonthlySummaryOut])
@analytics_limit
async def get_monthly_summary(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    months: int = Query(6, ge=1, le=24),
):
    return await monthly_summary(db, current_user.id, months=months)


@router.get("/categories", response_model=list[CategoryBreakdownOut])
@analytics_limit
async def get_category_breakdown(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    month: str | None = Query(None, description="Format: YYYY-MM"),
):
    year = month_number = None
    if month is not None:
        try:
            year, month_number = parse_month(month)
        except ValueError as exc:
            raise ValidationError("Month must use YYYY-MM") from exc
    return await category_breakdown(
        db,
        current_user.id,
        year=year,
        month=month_number,
    )


@router.get("/accounts", response_model=list[SpendingByAccountOut])
@analytics_limit
async def get_spending_by_account(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    month: str | None = Query(None, description="Format: YYYY-MM"),
):
    year = month_number = None
    if month is not None:
        try:
            year, month_number = parse_month(month)
        except ValueError as exc:
            raise ValidationError("Month must use YYYY-MM") from exc
    return await spending_by_account(
        db,
        current_user.id,
        year=year,
        month=month_number,
    )
