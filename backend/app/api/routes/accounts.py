from fastapi import APIRouter, Query, Request, Response

from app.core.dependencies import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.core.rate_limit import accounts_limit
from app.core.time import jakarta_day_start_utc, today_in_jakarta
from app.schemas.schemas import (
    AccountCreate,
    AccountOut,
    AccountUpdate,
    BalanceAdjustmentCreate,
    CurrentBalanceOut,
    TransactionOut,
)
from app.services import accounts as account_service
from app.services.ledger import account_balance
from app.services.transactions import list_transactions

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
@accounts_limit
def list_accounts(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    include_inactive: bool = False,
):
    return account_service.list_accounts(
        db,
        current_user.id,
        include_inactive=include_inactive,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=AccountOut, status_code=201)
@accounts_limit
def create_account(
    request: Request,
    response: Response,
    payload: AccountCreate,
    current_user: CurrentUser,
    db: DbSession,
):
    account = account_service.create_account(
        db,
        current_user.id,
        name=payload.name,
        bank=payload.bank,
        account_type=payload.type,
        color=payload.color,
        currency=payload.currency,
        parent_id=payload.parent_id,
        account_number=payload.account_number,
    )
    db.commit()
    db.refresh(account)
    return account


@router.get("/{account_id}/transactions", response_model=list[TransactionOut])
@accounts_limit
def get_account_transactions(
    account_id: int,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    account_service.get_account(db, current_user.id, account_id)
    return list_transactions(
        db,
        current_user.id,
        account_id=account_id,
        limit=limit,
        offset=offset,
    )


@router.get("/{account_id}/balance", response_model=CurrentBalanceOut)
@accounts_limit
def get_current_balance(
    account_id: int,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
):
    account = account_service.get_account(db, current_user.id, account_id)
    if not account.is_active:
        raise NotFoundError("Account not found")
    current_date = today_in_jakarta()
    return CurrentBalanceOut(
        account_id=account.id,
        currency=account.currency,
        balance=account_balance(
            db,
            current_user.id,
            account.id,
            as_of=current_date,
        ),
        as_of=jakarta_day_start_utc(current_date),
    )


@router.post(
    "/{account_id}/balance-adjustments",
    response_model=TransactionOut | None,
)
@accounts_limit
def create_balance_adjustment(
    account_id: int,
    request: Request,
    response: Response,
    payload: BalanceAdjustmentCreate,
    current_user: CurrentUser,
    db: DbSession,
):
    adjustment = account_service.create_balance_adjustment(
        db,
        current_user.id,
        account_id,
        payload.reported_balance,
        note=payload.note,
    )
    if adjustment is None:
        response.status_code = 200
        return None
    db.commit()
    db.refresh(adjustment)
    response.status_code = 201
    return adjustment


@router.get("/{account_id}", response_model=AccountOut)
@accounts_limit
def get_account(
    account_id: int,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
):
    return account_service.get_account(db, current_user.id, account_id)


@router.patch("/{account_id}", response_model=AccountOut)
@accounts_limit
def update_account(
    account_id: int,
    request: Request,
    response: Response,
    payload: AccountUpdate,
    current_user: CurrentUser,
    db: DbSession,
):
    account = account_service.update_account(
        db,
        current_user.id,
        account_id,
        payload.model_dump(exclude_unset=True),
    )
    db.commit()
    db.refresh(account)
    return account


@router.delete("/{account_id}", status_code=204)
@accounts_limit
def delete_account(
    account_id: int,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
):
    account_service.delete_account(db, current_user.id, account_id)
    db.commit()
    return Response(status_code=204)
