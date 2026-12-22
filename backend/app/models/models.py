from datetime import date as date_type
from datetime import datetime as dt
from datetime import timezone
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class BankEnum(str, Enum):
    BCA = "BCA"
    MANDIRI = "MANDIRI"
    JAGO = "JAGO"
    SEABANK = "SEABANK"
    OVO = "OVO"
    GOPAY = "GOPAY"
    MANDIRI_RDN = "MANDIRI_RDN"
    MT4 = "MT4"
    AJAIB_CRYPTO = "AJAIB_CRYPTO"
    CASH = "CASH"
    OTHER = "OTHER"


class AccountTypeEnum(str, Enum):
    SAVINGS = "SAVINGS"
    EWALLET = "EWALLET"
    INVESTMENT = "INVESTMENT"
    POCKET = "POCKET"


class TransactionTypeEnum(str, Enum):
    INCOME = "INCOME"
    EXPENSE = "EXPENSE"
    TRANSFER = "TRANSFER"
    ADJUSTMENT = "ADJUSTMENT"


class CategoryEnum(str, Enum):
    FOOD = "FOOD"
    TRANSPORT = "TRANSPORT"
    SHOPPING = "SHOPPING"
    BILLS = "BILLS"
    INVESTMENT = "INVESTMENT"
    SALARY = "SALARY"
    ENTERTAINMENT = "ENTERTAINMENT"
    HEALTH = "HEALTH"
    EDUCATION = "EDUCATION"
    TRANSFER = "TRANSFER"
    ADJUSTMENT = "ADJUSTMENT"
    OTHER = "OTHER"


class SourceEnum(str, Enum):
    MANUAL = "MANUAL"
    PDF = "PDF"
    MIGRATION = "MIGRATION"


class CurrencyEnum(str, Enum):
    IDR = "IDR"
    USD = "USD"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    username: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    token_version: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.now(timezone.utc)
    )

    accounts: Mapped[list["Account"]] = relationship(
        "Account", back_populates="user"
    )
    transactions: Mapped[list["Transaction"]] = relationship(
        "Transaction", back_populates="user"
    )


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        Index(
            "uq_accounts_active_user_name_currency",
            "user_id",
            "name",
            "currency",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id"), default=None
    )
    account_number: Mapped[str | None] = mapped_column(
        String(4), nullable=True
    )
    name: Mapped[str] = mapped_column(String(100))
    bank: Mapped[BankEnum] = mapped_column(SAEnum(BankEnum))
    type: Mapped[AccountTypeEnum] = mapped_column(SAEnum(AccountTypeEnum))
    color: Mapped[str] = mapped_column(String(20))
    currency: Mapped[CurrencyEnum] = mapped_column(
        SAEnum(CurrencyEnum), default=CurrencyEnum.IDR
    )
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.now(timezone.utc)
    )

    user: Mapped["User"] = relationship("User", back_populates="accounts")
    children: Mapped[list["Account"]] = relationship(
        "Account", back_populates="parent"
    )
    parent: Mapped["Account | None"] = relationship(
        "Account", back_populates="children", remote_side=[id]
    )
    transactions: Mapped[list["Transaction"]] = relationship(
        "Transaction", back_populates="account"
    )


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount != 0", name="ck_transactions_amount_not_zero"),
        CheckConstraint(
            "(type != 'INCOME' OR amount > 0)",
            name="ck_transactions_income_positive",
        ),
        CheckConstraint(
            "(type != 'EXPENSE' OR amount < 0)",
            name="ck_transactions_expense_negative",
        ),
        CheckConstraint(
            "(type != 'TRANSFER' OR transfer_group_id IS NOT NULL)",
            name="ck_transactions_transfer_group",
        ),
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_transactions_user_idempotency",
        ),
        UniqueConstraint(
            "user_id",
            "source_row_hash",
            name="uq_transactions_user_source_row_hash",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id"), nullable=False
    )
    date: Mapped[date_type] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    type: Mapped[TransactionTypeEnum] = mapped_column(
        SAEnum(TransactionTypeEnum)
    )
    category: Mapped[CategoryEnum] = mapped_column(SAEnum(CategoryEnum))
    note: Mapped[str] = mapped_column(String(255), default="")
    source: Mapped[SourceEnum] = mapped_column(
        SAEnum(SourceEnum), default=SourceEnum.MANUAL
    )
    currency: Mapped[CurrencyEnum] = mapped_column(
        SAEnum(CurrencyEnum), default=CurrencyEnum.IDR
    )
    transfer_group_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    source_row_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), default=lambda: dt.now(timezone.utc)
    )
    updated_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True),
        default=lambda: dt.now(timezone.utc),
        onupdate=lambda: dt.now(timezone.utc),
    )

    account: Mapped["Account"] = relationship(
        "Account", back_populates="transactions"
    )
    user: Mapped["User"] = relationship("User", back_populates="transactions")
