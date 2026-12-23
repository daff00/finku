import asyncio
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.errors import (
    ConflictError,
    ExchangeRateUnavailableError,
    InsufficientFundsError,
    NotFoundError,
    ValidationError,
)
from app.core.database import Base
from app.models.models import (
    Account,
    AccountTypeEnum,
    BankEnum,
    CategoryEnum,
    CurrencyEnum,
    SourceEnum,
    Transaction,
    TransactionTypeEnum,
    User,
)
from app.parsers.base_parser import BaseParser, ParsedTransaction
from app.services import analytics, exchange_rate
from app.services.accounts import (
    create_account,
    create_balance_adjustment,
    delete_account,
    list_accounts,
    update_account,
)
from app.services.analytics import net_worth
from app.services.exchange_rate import get_exchange_rate
from app.services.import_service import source_row_hash
from app.services.import_service import (
    MAX_IMPORT_BYTES,
    import_bca_statement,
)
from app.services.ledger import account_balance
from app.services.transactions import (
    create_transaction,
    delete_transaction,
    update_transaction,
)
from app.services.transfers import create_transfer


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine)
    try:
        user = User(
            username="service-user",
            password_hash="unused",
            display_name="Service User",
            is_active=True,
        )
        session.add(user)
        session.flush()
        yield session, user.id
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def _account(
    db: Session,
    user_id: int,
    name: str,
    *,
    bank: BankEnum = BankEnum.BCA,
    currency: CurrencyEnum = CurrencyEnum.IDR,
) -> Account:
    account = Account(
        user_id=user_id,
        name=name,
        bank=bank,
        type=AccountTypeEnum.SAVINGS,
        color="#0066AE",
        currency=currency,
        is_active=True,
    )
    db.add(account)
    db.flush()
    return account


def _row(
    user_id: int,
    account_id: int,
    amount: str,
    transaction_type: TransactionTypeEnum,
    *,
    transaction_date: date | None = None,
    source: SourceEnum = SourceEnum.MANUAL,
    currency: CurrencyEnum = CurrencyEnum.IDR,
    **fields,
) -> Transaction:
    return Transaction(
        user_id=user_id,
        account_id=account_id,
        date=transaction_date or date.today(),
        amount=Decimal(amount),
        type=transaction_type,
        category=(
            CategoryEnum.ADJUSTMENT
            if transaction_type == TransactionTypeEnum.ADJUSTMENT
            else CategoryEnum.OTHER
        ),
        note="test row",
        source=source,
        currency=currency,
        **fields,
    )


def test_account_balance_sums_signed_rows_and_scopes_owner(db):
    session, user_id = db
    account = _account(session, user_id, "Main")
    session.add_all(
        [
            _row(user_id, account.id, "1000", TransactionTypeEnum.ADJUSTMENT),
            _row(user_id, account.id, "-150", TransactionTypeEnum.EXPENSE),
            _row(
                user_id,
                account.id,
                "500",
                TransactionTypeEnum.INCOME,
                transaction_date=date.today() + timedelta(days=1),
            ),
        ]
    )
    session.flush()

    assert account_balance(session, user_id, account.id) == Decimal("850.00")

    foreign_user = User(
        username="other-user",
        password_hash="unused",
        display_name="Other User",
        is_active=True,
    )
    session.add(foreign_user)
    session.flush()
    foreign_account = _account(session, foreign_user.id, "Private")
    with pytest.raises(NotFoundError):
        account_balance(session, user_id, foreign_account.id)


def test_negative_expense_is_rejected_by_service_and_database_check(db):
    session, user_id = db
    account = _account(session, user_id, "Main")
    session.add(_row(user_id, account.id, "100", TransactionTypeEnum.ADJUSTMENT))
    session.commit()

    with pytest.raises(ValidationError):
        create_transaction(
            session,
            user_id,
            account_id=account.id,
            transaction_date=date.today(),
            amount=Decimal("-1"),
            transaction_type=TransactionTypeEnum.EXPENSE,
            category=CategoryEnum.FOOD,
        )
    with pytest.raises(ValidationError):
        create_transaction(
            session,
            user_id,
            account_id=account.id,
            transaction_date=date.today(),
            amount=Decimal("0.001"),
            transaction_type=TransactionTypeEnum.EXPENSE,
            category=CategoryEnum.FOOD,
        )

    with pytest.raises(IntegrityError):
        session.add(
            _row(user_id, account.id, "1", TransactionTypeEnum.EXPENSE)
        )
        session.flush()
    session.rollback()


def test_insufficient_expense_rolls_back_mutation(db):
    session, user_id = db
    account = _account(session, user_id, "Main")
    session.add(_row(user_id, account.id, "100", TransactionTypeEnum.ADJUSTMENT))
    session.commit()

    with pytest.raises(InsufficientFundsError):
        create_transaction(
            session,
            user_id,
            account_id=account.id,
            transaction_date=date.today(),
            amount=Decimal("101"),
            transaction_type=TransactionTypeEnum.EXPENSE,
            category=CategoryEnum.FOOD,
        )

    assert account_balance(session, user_id, account.id) == Decimal("100.00")
    assert (
        session.query(Transaction)
        .filter(Transaction.account_id == account.id)
        .count()
        == 1
    )


def test_balance_adjustment_sets_reported_amount_without_snapshot(db):
    session, user_id = db
    account = _account(session, user_id, "Main")
    adjustment = create_balance_adjustment(
        session,
        user_id,
        account.id,
        Decimal("400000"),
        note="BCA statement balance",
    )
    assert adjustment is not None
    assert adjustment.type == TransactionTypeEnum.ADJUSTMENT
    assert adjustment.amount == Decimal("400000.00")
    assert account_balance(session, user_id, account.id) == Decimal("400000.00")
    assert (
        create_balance_adjustment(
            session,
            user_id,
            account.id,
            Decimal("400000"),
            note="No difference",
        )
        is None
    )


def test_account_services_scope_create_update_and_soft_delete(db):
    session, user_id = db
    parent = create_account(
        session,
        user_id,
        name="Parent",
        bank=BankEnum.BCA,
        account_type=AccountTypeEnum.SAVINGS,
        color="#0066AE",
    )
    child = create_account(
        session,
        user_id,
        name="Pocket",
        bank=BankEnum.BCA,
        account_type=AccountTypeEnum.POCKET,
        color="#0066AE",
        parent_id=parent.id,
    )
    assert child.parent_id == parent.id
    with pytest.raises(ConflictError):
        create_account(
            session,
            user_id,
            name="Parent",
            bank=BankEnum.BCA,
            account_type=AccountTypeEnum.SAVINGS,
            color="#0066AE",
        )

    updated = update_account(
        session,
        user_id,
        child.id,
        {"name": "Pocket renamed", "color": "#00B14F"},
    )
    assert updated.name == "Pocket renamed"
    assert len(list_accounts(session, user_id)) == 2
    assert delete_account(session, user_id, child.id)
    assert not delete_account(session, user_id, child.id)
    assert [account.id for account in list_accounts(session, user_id)] == [
        parent.id
    ]


def test_transaction_replay_update_and_idempotent_delete(db):
    session, user_id = db
    account = _account(session, user_id, "Main")
    session.add(_row(user_id, account.id, "100", TransactionTypeEnum.ADJUSTMENT))
    session.commit()
    payload = {
        "account_id": account.id,
        "transaction_date": date.today(),
        "amount": Decimal("20"),
        "transaction_type": TransactionTypeEnum.EXPENSE,
        "category": CategoryEnum.FOOD,
        "note": "Meal",
        "idempotency_key": "meal-key",
    }
    created = create_transaction(session, user_id, **payload)
    replay = create_transaction(session, user_id, **payload)
    assert replay.id == created.id
    session.commit()
    with pytest.raises(ValidationError):
        create_transaction(session, user_id, **{**payload, "amount": Decimal("21")})

    with pytest.raises(InsufficientFundsError):
        update_transaction(
            session,
            user_id,
            created.id,
            {"amount": Decimal("101")},
        )
    assert account_balance(session, user_id, account.id) == Decimal("80.00")
    updated = update_transaction(
        session,
        user_id,
        created.id,
        {"amount": Decimal("10"), "note": "Updated meal"},
    )
    assert updated.amount == Decimal("-10.00")
    assert account_balance(session, user_id, account.id) == Decimal("90.00")
    assert delete_transaction(session, user_id, created.id)
    assert not delete_transaction(session, user_id, created.id)
    assert account_balance(session, user_id, account.id) == Decimal("100.00")


def test_transfer_same_and_cross_currency_replay_source_key_only(db):
    session, user_id = db
    source = _account(session, user_id, "BCA Main")
    destination = _account(session, user_id, "Cash", bank=BankEnum.CASH)
    usd = _account(
        session,
        user_id,
        "USD Wallet",
        currency=CurrencyEnum.USD,
    )
    session.add(_row(user_id, source.id, "1000000", TransactionTypeEnum.ADJUSTMENT))
    session.flush()

    same = create_transfer(
        session,
        user_id,
        from_account_id=source.id,
        to_account_id=destination.id,
        transfer_date=date.today(),
        amount=Decimal("400000"),
        fee=Decimal("1"),
        note="BCA to Cash",
        idempotency_key="same-currency-key",
    )
    replay = create_transfer(
        session,
        user_id,
        from_account_id=source.id,
        to_account_id=destination.id,
        transfer_date=date.today(),
        amount=Decimal("400000"),
        fee=Decimal("1"),
        note="BCA to Cash",
        idempotency_key="same-currency-key",
    )
    assert [row.id for row in replay] == [row.id for row in same]
    assert same[0].amount == Decimal("-400000.00")
    assert same[1].amount == Decimal("400000.00")
    assert same[2].amount == Decimal("-1.00")
    assert account_balance(session, user_id, source.id) == Decimal("599999.00")
    assert account_balance(session, user_id, destination.id) == Decimal("400000.00")
    assert same[0].idempotency_key == "same-currency-key"
    assert all(row.idempotency_key is None for row in same[1:])
    with pytest.raises(ValidationError) as error:
        create_transfer(
            session,
            user_id,
            from_account_id=source.id,
            to_account_id=destination.id,
            transfer_date=date.today(),
            amount=Decimal("400001"),
            fee=Decimal("1"),
            note="BCA to Cash",
            idempotency_key="same-currency-key",
        )
    assert error.value.status_code == 422

    cross = create_transfer(
        session,
        user_id,
        from_account_id=source.id,
        to_account_id=usd.id,
        transfer_date=date.today(),
        from_amount=Decimal("20"),
        to_amount=Decimal("1.25"),
        note="FX transfer",
    )
    assert cross[0].amount == Decimal("-20.00")
    assert cross[1].amount == Decimal("1.25")
    assert cross[0].currency == CurrencyEnum.IDR
    assert cross[1].currency == CurrencyEnum.USD
    assert cross[0].transfer_group_id == cross[1].transfer_group_id


def test_net_worth_converts_each_usd_account_once(db, monkeypatch):
    session, user_id = db
    usd_accounts = [
        _account(session, user_id, "USD one", currency=CurrencyEnum.USD),
        _account(session, user_id, "USD two", currency=CurrencyEnum.USD),
    ]
    session.add_all(
        [
            _row(
                user_id,
                usd_accounts[0].id,
                "2",
                TransactionTypeEnum.ADJUSTMENT,
                currency=CurrencyEnum.USD,
            ),
            _row(
                user_id,
                usd_accounts[1].id,
                "3",
                TransactionTypeEnum.ADJUSTMENT,
                currency=CurrencyEnum.USD,
            ),
        ]
    )
    session.flush()
    calls = []

    async def rate_lookup(from_currency, to_currency):
        calls.append((from_currency, to_currency))
        return type(
            "Rate",
            (),
            {"rate": Decimal("16000"), "is_stale": False},
        )()

    monkeypatch.setattr(analytics, "get_exchange_rate", rate_lookup)
    result = asyncio.run(net_worth(session, user_id))

    assert calls == [("USD", "IDR"), ("USD", "IDR")]
    assert [row.balance for row in result.per_account] == [
        Decimal("2.00"),
        Decimal("3.00"),
    ]
    assert [row.idr_balance for row in result.per_account] == [
        Decimal("32000.00"),
        Decimal("48000.00"),
    ]
    assert result.total == Decimal("80000.00")


def test_exchange_rate_returns_stale_pair_or_fails_without_one():
    async def exercise():
        exchange_rate.clear_cache()

        async def available(_from_currency, _to_currency):
            return Decimal("16000")

        async def unavailable(_from_currency, _to_currency):
            raise ExchangeRateUnavailableError("provider unavailable")

        fresh = await get_exchange_rate(
            "USD", "IDR", force_refresh=True, provider=available
        )
        stale = await get_exchange_rate(
            "USD", "IDR", force_refresh=True, provider=unavailable
        )
        assert fresh.rate == Decimal("16000")
        assert not fresh.is_stale
        assert stale.rate == Decimal("16000")
        assert stale.is_stale

        exchange_rate.clear_cache()
        with pytest.raises(ExchangeRateUnavailableError):
            await get_exchange_rate(
                "EUR", "IDR", force_refresh=True, provider=unavailable
            )

    asyncio.run(exercise())


class _FakeParser(BaseParser):
    def __init__(
        self,
        rows: list[ParsedTransaction],
        statement_period: tuple[date, date] | None = None,
    ):
        self.rows = rows
        self.statement_period = statement_period

    def parse(self, _file_bytes: bytes) -> list[ParsedTransaction]:
        return self.rows


def test_transfer_delete_removes_group_and_blocks_direct_fee_delete(db):
    session, user_id = db
    source = _account(session, user_id, "Source")
    destination = _account(session, user_id, "Destination")
    session.add(_row(user_id, source.id, "1000", TransactionTypeEnum.ADJUSTMENT))
    session.commit()
    rows = create_transfer(
        session,
        user_id,
        from_account_id=source.id,
        to_account_id=destination.id,
        transfer_date=date.today(),
        amount=Decimal("100"),
        fee=Decimal("5"),
        note="With fee",
    )
    with pytest.raises(ConflictError):
        delete_transaction(session, user_id, rows[2].id)
    assert delete_transaction(session, user_id, rows[0].id)
    assert account_balance(session, user_id, source.id) == Decimal("1000.00")
    assert account_balance(session, user_id, destination.id) == Decimal("0.00")
    assert (
        session.query(Transaction)
        .filter(Transaction.transfer_group_id == rows[0].transfer_group_id)
        .count()
        == 0
    )


def test_insufficient_transfer_rolls_back_all_group_rows(db):
    session, user_id = db
    source = _account(session, user_id, "Source")
    destination = _account(session, user_id, "Destination")
    session.add(_row(user_id, source.id, "100", TransactionTypeEnum.ADJUSTMENT))
    session.commit()

    with pytest.raises(InsufficientFundsError):
        create_transfer(
            session,
            user_id,
            from_account_id=source.id,
            to_account_id=destination.id,
            transfer_date=date.today(),
            amount=Decimal("100"),
            fee=Decimal("1"),
            note="Insufficient",
        )

    assert account_balance(session, user_id, source.id) == Decimal("100.00")
    assert account_balance(session, user_id, destination.id) == Decimal("0.00")
    assert (
        session.query(Transaction)
        .filter(Transaction.transfer_group_id.is_not(None))
        .count()
        == 0
    )


def test_import_uses_occurrence_hash_and_reports_overlap(db):
    session, user_id = db
    account = _account(session, user_id, "BCA Main")
    repeated = ParsedTransaction(
        date=date.today(),
        amount=Decimal("19400"),
        type=TransactionTypeEnum.EXPENSE,
        description="Kopi",
        note="Kopi",
        category=CategoryEnum.FOOD,
    )
    parser = _FakeParser(
        [repeated, repeated],
        (
            date.today() - timedelta(days=5),
            date.today() + timedelta(days=5),
        ),
    )
    session.add(
        _row(
            user_id,
            account.id,
            "-1",
            TransactionTypeEnum.EXPENSE,
            transaction_date=date.today() - timedelta(days=3),
            source=SourceEnum.PDF,
            source_row_hash="overlapping-source-row",
        )
    )
    session.flush()
    pdf = b"%PDF-1.4 test"

    first = import_bca_statement(
        session,
        user_id,
        account.id,
        pdf,
        content_type="application/pdf",
        parser=parser,
    )
    hashes = [
        row[0]
        for row in session.query(Transaction.source_row_hash)
        .filter(
            Transaction.account_id == account.id,
            Transaction.source_row_hash != "overlapping-source-row",
        )
        .order_by(Transaction.id)
        .all()
    ]
    second = import_bca_statement(
        session,
        user_id,
        account.id,
        pdf,
        content_type="application/pdf",
        parser=parser,
    )

    assert first.imported == 2
    assert first.duplicates == 0
    assert len(set(hashes)) == 2
    assert second.imported == 0
    assert second.duplicates == 2
    assert second.warnings
    assert all(
        row.amount == Decimal("-19400.00")
        for row in session.query(Transaction)
        .filter(
            Transaction.account_id == account.id,
            Transaction.source_row_hash != "overlapping-source-row",
        )
        .all()
    )


def test_source_row_hash_uses_running_balance():
    transaction = ParsedTransaction(
        date=date.today(),
        amount=Decimal("19400"),
        type=TransactionTypeEnum.EXPENSE,
        description="Kopi",
        note="Kopi",
        category=CategoryEnum.FOOD,
        running_balance=Decimal("100000"),
    )
    changed_balance = ParsedTransaction(
        date=transaction.date,
        amount=transaction.amount,
        type=transaction.type,
        description=transaction.description,
        note=transaction.note,
        category=transaction.category,
        running_balance=Decimal("100001"),
    )

    assert source_row_hash(1, transaction, 0) != source_row_hash(
        1,
        changed_balance,
        0,
    )


@pytest.mark.parametrize(
    ("content_type", "content", "message"),
    [
        ("text/plain", b"%PDF-1.4 test", "content type"),
        ("application/pdf", b"not a pdf", "signature"),
    ],
)
def test_import_rejects_invalid_file_type_before_parsing(
    db,
    content_type,
    content,
    message,
):
    session, user_id = db
    account = _account(session, user_id, "BCA Main")
    parser = _FakeParser([])
    with pytest.raises(ValidationError, match=message):
        import_bca_statement(
            session,
            user_id,
            account.id,
            content,
            content_type=content_type,
            parser=parser,
        )


def test_import_rejects_oversized_pdf_before_parsing(db):
    session, user_id = db
    account = _account(session, user_id, "BCA Main")
    parser = _FakeParser([])
    content = b"%PDF-" + b"0" * MAX_IMPORT_BYTES
    with pytest.raises(ValidationError, match="10 MiB"):
        import_bca_statement(
            session,
            user_id,
            account.id,
            content,
            content_type="application/pdf",
            parser=parser,
        )
