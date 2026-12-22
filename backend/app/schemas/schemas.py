from datetime import date as date_type
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.models import (
    AccountTypeEnum,
    BankEnum,
    CategoryEnum,
    CurrencyEnum,
    SourceEnum,
    TransactionTypeEnum,
)


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    bank: BankEnum
    type: AccountTypeEnum
    color: str = Field(max_length=20)
    currency: CurrencyEnum = CurrencyEnum.IDR
    parent_id: int | None = None
    account_number: str | None = Field(default=None, max_length=4)


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    parent_id: int | None
    account_number: str | None
    name: str
    bank: BankEnum
    type: AccountTypeEnum
    color: str
    currency: CurrencyEnum
    is_active: bool
    created_at: datetime


class AccountUpdate(BaseModel):
    parent_id: int | None = None
    name: str | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, max_length=20)
    currency: CurrencyEnum | None = None
    is_active: bool | None = None
    account_number: str | None = Field(default=None, max_length=4)


class CurrentBalanceOut(BaseModel):
    account_id: int
    currency: CurrencyEnum
    balance: Decimal
    as_of: datetime


class BalanceAdjustmentCreate(BaseModel):
    reported_balance: Decimal = Field(ge=0)
    note: str = Field(default="Balance adjustment", max_length=255)


class TransactionCreate(BaseModel):
    date: date_type
    amount: Decimal = Field(gt=0)
    type: TransactionTypeEnum
    category: CategoryEnum
    note: str = Field(default="", max_length=255)
    currency: CurrencyEnum | None = None
    account_id: int


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    account_id: int
    date: date_type
    amount: Decimal
    type: TransactionTypeEnum
    category: CategoryEnum
    note: str
    source: SourceEnum
    currency: CurrencyEnum
    transfer_group_id: str | None
    created_at: datetime
    updated_at: datetime


class TransactionUpdate(BaseModel):
    date: date_type | None = None
    amount: Decimal | None = Field(default=None, gt=0)
    type: TransactionTypeEnum | None = None
    category: CategoryEnum | None = None
    note: str | None = Field(default=None, max_length=255)


class TransferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_account_id: int
    to_account_id: int
    date: date_type
    amount: Decimal | None = Field(default=None, gt=0)
    from_amount: Decimal | None = Field(default=None, gt=0)
    to_amount: Decimal | None = Field(default=None, gt=0)
    fee: Decimal = Field(default=Decimal("0"), ge=0)
    note: str = Field(default="", max_length=255)


class ImportResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    total_parsed: int
    imported: int
    duplicates: int
    errors: int
    error_details: list[str]
    warnings: list[str]


class AccountBalanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    account_id: int
    name: str
    bank: BankEnum
    color: str
    currency: CurrencyEnum
    balance: Decimal
    idr_balance: Decimal
    is_stale: bool = False


class SpendingByAccountOut(BaseModel):
    account_id: int
    name: str
    bank: BankEnum
    color: str
    balance: Decimal


class NetWorthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    total: Decimal
    per_account: list[AccountBalanceOut]


class MonthlySummaryOut(BaseModel):
    month: str
    income: Decimal
    expenses: Decimal
    savings: Decimal


class CategoryBreakdownOut(BaseModel):
    category: CategoryEnum
    total: Decimal
    percentage: float


class ExchangeRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    from_currency: str = Field(alias="from")
    to_currency: str = Field(alias="to")
    rate: Decimal
    fetched_at: datetime
    cached: bool
    is_stale: bool


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str
    display_name: str = Field(min_length=1, max_length=100)

    @field_validator("password")
    @classmethod
    def password_max_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password cannot be longer than 72 characters")
        return value


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    display_name: str
    is_active: bool
    created_at: datetime


class ProfileUpdate(BaseModel):
    display_name: str

    @field_validator("display_name")
    @classmethod
    def display_name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Display name cannot be empty")
        return value.strip()


class PasswordChange(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def new_password_length(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("Password must be at least 8 characters")
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password cannot be longer than 72 characters")
        return value