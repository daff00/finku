from datetime import date

from fastapi import APIRouter, HTTPException, Request, Response

from app.core.dependencies import CurrentUser, DbSession
from app.core.rate_limit import balances_limit
from app.models.models import Account, Balance
from app.schemas.schemas import BalanceCreate, BalanceOut
from app.services.balances import compute_current_balance

router = APIRouter(prefix="/balances", tags=["balances"])


@router.get("", response_model=list[BalanceOut])
@router.get("/", response_model=list[BalanceOut], include_in_schema=False)
@balances_limit
def list_balances(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    account_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
):
    q = db.query(Balance).filter(
        Balance.user_id == current_user.id
    )
    if account_id:
        q = q.filter(Balance.account_id == account_id)
    return (
        q.order_by(Balance.recorded_at.desc(), Balance.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.post("", response_model=BalanceOut, status_code=201)
@router.post("/", response_model=BalanceOut, status_code=201, include_in_schema=False)
@balances_limit
def create_balance(
    request: Request,
    response: Response,
    payload: BalanceCreate,
    current_user: CurrentUser,
    db: DbSession,
):
    account = db.query(Account).filter(
        Account.id == payload.account_id,
        Account.user_id == current_user.id,
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    if payload.amount < 0:
        raise HTTPException(
            status_code=400,
            detail="Balance amount cannot be negative",
        )

    data = payload.model_dump(exclude_unset=True)
    balance = Balance(
        user_id=current_user.id,
        **data,
    )
    db.add(balance)
    db.commit()
    db.refresh(balance)
    return balance


@router.get("/{account_id}/latest", response_model=BalanceOut)
@balances_limit
def get_latest_balance(
    account_id: int,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
):
    account = db.query(Account).filter(
        Account.id == account_id,
        Account.user_id == current_user.id,
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    computed_amount = compute_current_balance(db, current_user.id, account_id)

    # Return in the same BalanceOut shape the frontend already expects,
    # but with a live-computed amount instead of a stale stored snapshot.
    latest_snapshot = (
        db.query(Balance)
        .filter(Balance.account_id == account_id, Balance.user_id == current_user.id)
        .order_by(Balance.recorded_at.desc(), Balance.id.desc())
        .first()
    )

    return BalanceOut(
        id=latest_snapshot.id if latest_snapshot else 0,
        account_id=account_id,
        amount=computed_amount,
        recorded_at=latest_snapshot.recorded_at if latest_snapshot else date.today(),
    )