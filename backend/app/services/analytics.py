from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.money import quantize_money
from app.core.query import scoped_query
from app.core.time import month_range, today_in_jakarta
from app.models.models import (
    Account,
    CategoryEnum,
    CurrencyEnum,
    Transaction,
    TransactionTypeEnum,
)
from app.services.exchange_rate import get_exchange_rate
from app.services.ledger import account_balance


@dataclass(frozen=True)
class AccountNetWorth:
    account_id: int
    name: str
    bank: str
    color: str
    currency: CurrencyEnum
    balance: Decimal
    idr_balance: Decimal
    is_stale: bool = False


@dataclass(frozen=True)
class NetWorth:
    total: Decimal
    per_account: list[AccountNetWorth]


async def net_worth(db: Session, user_id: int) -> NetWorth:
    accounts = (
        scoped_query(db, Account, user_id)
        .filter(Account.is_active.is_(True))
        .order_by(Account.id.asc())
        .all()
    )
    total = Decimal("0")
    per_account: list[AccountNetWorth] = []
    for account in accounts:
        native_balance = account_balance(db, user_id, account.id)
        is_stale = False
        if account.currency == CurrencyEnum.IDR:
            idr_balance = native_balance
        else:
            rate = await get_exchange_rate(account.currency.value, "IDR")
            idr_balance = quantize_money(native_balance * rate.rate)
            is_stale = rate.is_stale
        total += idr_balance
        per_account.append(
            AccountNetWorth(
                account_id=account.id,
                name=account.name,
                bank=account.bank.value,
                color=account.color,
                currency=account.currency,
                balance=native_balance,
                idr_balance=idr_balance,
                is_stale=is_stale,
            )
        )
    return NetWorth(quantize_money(total), per_account)


async def monthly_summary(
    db: Session,
    user_id: int,
    *,
    months: int = 6,
    today: date | None = None,
) -> list[dict[str, Decimal | str]]:
    if months < 1 or months > 24:
        raise ValueError("months must be between 1 and 24")
    current_day = today or today_in_jakarta()
    current_index = current_day.year * 12 + current_day.month - 1
    start_index = current_index - months + 1
    start_year, start_month_index = divmod(start_index, 12)
    start_date = date(start_year, start_month_index + 1, 1)
    rows = (
        scoped_query(db, Transaction, user_id)
        .filter(
            Transaction.date >= start_date,
            Transaction.date <= current_day,
            Transaction.type.in_(
                (TransactionTypeEnum.INCOME, TransactionTypeEnum.EXPENSE)
            ),
        )
        .order_by(Transaction.date.asc())
        .all()
    )
    totals: dict[str, tuple[Decimal, Decimal]] = {}
    for offset in range(months):
        index = start_index + offset
        year, month_index = divmod(index, 12)
        totals[f"{year}-{month_index + 1:02d}"] = (
            Decimal("0"),
            Decimal("0"),
        )
    for row in rows:
        label = f"{row.date.year}-{row.date.month:02d}"
        amount = await _to_idr(row.amount, row.currency)
        income, expenses = totals[label]
        if row.type == TransactionTypeEnum.INCOME:
            income += amount
        else:
            expenses += abs(amount)
        totals[label] = income, expenses
    return [
        {
            "month": month,
            "income": quantize_money(income),
            "expenses": quantize_money(expenses),
            "savings": quantize_money(income - expenses),
        }
        for month, (income, expenses) in totals.items()
    ]


async def category_breakdown(
    db: Session,
    user_id: int,
    *,
    year: int | None = None,
    month: int | None = None,
) -> list[dict[str, CategoryEnum | Decimal | float]]:
    today = today_in_jakarta()
    start, end = month_range(
        year if year is not None else today.year,
        month if month is not None else today.month,
    )
    rows = (
        scoped_query(db, Transaction, user_id)
        .filter(
            Transaction.type == TransactionTypeEnum.EXPENSE,
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .all()
    )
    totals: dict[CategoryEnum, Decimal] = {}
    for row in rows:
        totals[row.category] = totals.get(row.category, Decimal("0")) + abs(
            await _to_idr(row.amount, row.currency)
        )
    grand_total = sum(totals.values(), Decimal("0"))
    return [
        {
            "category": category,
            "total": quantize_money(total),
            "percentage": (
                float(total / grand_total * 100) if grand_total else 0.0
            ),
        }
        for category, total in sorted(
            totals.items(),
            key=lambda item: item[1],
            reverse=True,
        )
    ]


async def spending_by_account(
    db: Session,
    user_id: int,
    *,
    year: int | None = None,
    month: int | None = None,
) -> list[dict[str, int | str | Decimal]]:
    today = today_in_jakarta()
    start, end = month_range(
        year if year is not None else today.year,
        month if month is not None else today.month,
    )
    rows = (
        scoped_query(db, Transaction, user_id)
        .filter(
            Transaction.type == TransactionTypeEnum.EXPENSE,
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .all()
    )
    totals: dict[int, Decimal] = {}
    for row in rows:
        totals[row.account_id] = totals.get(row.account_id, Decimal("0")) + abs(
            await _to_idr(row.amount, row.currency)
        )
    accounts = {
        account.id: account
        for account in scoped_query(db, Account, user_id)
        .filter(Account.id.in_(totals.keys()))
        .all()
    }
    return [
        {
            "account_id": account_id,
            "name": accounts[account_id].name,
            "bank": accounts[account_id].bank.value,
            "color": accounts[account_id].color,
            "balance": quantize_money(total),
        }
        for account_id, total in sorted(
            totals.items(),
            key=lambda item: item[1],
            reverse=True,
        )
        if account_id in accounts
    ]


async def _to_idr(amount: Decimal, currency: CurrencyEnum) -> Decimal:
    if currency == CurrencyEnum.IDR:
        return amount
    rate = await get_exchange_rate(currency.value, "IDR")
    return quantize_money(amount * rate.rate)
