import hashlib
from collections import defaultdict
from decimal import Decimal

from loguru import logger
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.core.money import quantize_money, to_money
from app.core.query import scoped_query
from app.models.models import (
    Account,
    CategoryEnum,
    SourceEnum,
    Transaction,
    TransactionTypeEnum,
)
from app.parsers.base_parser import BaseParser, ImportResult, ParsedTransaction
from app.services.ledger import account_balance


MAX_IMPORT_BYTES = 10 * 1024 * 1024
PDF_CONTENT_TYPE = "application/pdf"


def source_row_hash(
    account_id: int,
    row: ParsedTransaction,
    occurrence_ordinal: int,
) -> str:
    signed_amount = _signed_amount(row)
    identity = [
        str(account_id),
        row.date.isoformat(),
        row.type.value,
        format(signed_amount, "f"),
        " ".join(row.description.split()),
    ]
    if row.running_balance is not None:
        identity.append("balance=" + format(to_money(row.running_balance), "f"))
    else:
        identity.append("occurrence=" + str(occurrence_ordinal))
    return hashlib.sha256("|".join(identity).encode("utf-8")).hexdigest()


def import_bca_statement(
    db: Session,
    user_id: int,
    account_id: int,
    file_bytes: bytes,
    *,
    content_type: str,
    parser: BaseParser | None = None,
) -> ImportResult:
    account = scoped_query(db, Account, user_id).filter(
        Account.id == account_id,
        Account.is_active.is_(True),
    ).first()
    if account is None:
        raise NotFoundError("Account not found")
    if account.bank.value != "BCA":
        raise ValidationError("Only BCA statements are supported")
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise ValidationError("PDF file must be 10 MiB or smaller")
    if content_type.partition(";")[0].strip().lower() != PDF_CONTENT_TYPE:
        raise ValidationError("Upload must use application/pdf content type")
    if not file_bytes.startswith(b"%PDF-"):
        raise ValidationError("Upload does not have a valid PDF signature")

    if parser is None:
        from app.parsers.bca_pdf import BcaPdfParser

        parser = BcaPdfParser()
    try:
        parsed = parser.parse(file_bytes)
    except Exception as exc:
        logger.exception("BCA statement parsing failed")
        raise ValidationError("Unable to parse the uploaded BCA statement") from exc
    if not parsed:
        raise ValidationError("No transactions could be parsed from the statement")

    parsed_period = parser.statement_period
    start_date, end_date = parsed_period or (
        min(row.date for row in parsed),
        max(row.date for row in parsed),
    )
    has_overlap = (
        scoped_query(db, Transaction, user_id)
        .filter(
            Transaction.account_id == account_id,
            Transaction.source == SourceEnum.PDF,
            Transaction.date >= start_date,
            Transaction.date <= end_date,
        )
        .first()
        is not None
    )
    warnings = (
        [
            "Existing PDF transactions overlap this statement period; "
            "duplicate rows are skipped by source-row identity."
        ]
        if has_overlap
        else []
    )

    seen_occurrences: dict[tuple[object, ...], int] = defaultdict(int)
    known_hashes: set[str] = set()
    error_details: list[str] = []
    rows_to_add: list[Transaction] = []
    imported = 0
    duplicates = 0
    for row in parsed:
        try:
            signed_amount = _signed_amount(row)
            if row.type not in (
                TransactionTypeEnum.INCOME,
                TransactionTypeEnum.EXPENSE,
            ):
                raise ValidationError(
                    "BCA parser returned an unsupported transaction type"
                )
            normalized_description = " ".join(row.description.split())
            occurrence_key = (
                row.date,
                row.type,
                signed_amount,
                normalized_description,
            )
            ordinal = seen_occurrences[occurrence_key]
            seen_occurrences[occurrence_key] += 1
            row_hash = source_row_hash(account_id, row, ordinal)
            if row_hash in known_hashes:
                duplicates += 1
                continue
            known_hashes.add(row_hash)

            existing = scoped_query(db, Transaction, user_id).filter(
                Transaction.account_id == account_id,
                Transaction.source_row_hash == row_hash,
            ).first()
            if existing is not None:
                duplicates += 1
                continue
            rows_to_add.append(
                Transaction(
                    user_id=user_id,
                    account_id=account_id,
                    date=row.date,
                    amount=signed_amount,
                    type=row.type,
                    category=row.category or CategoryEnum.OTHER,
                    note=(row.note or row.description)[:255],
                    source=SourceEnum.PDF,
                    currency=account.currency,
                    source_row_hash=row_hash,
                )
            )
            imported += 1
        except ValidationError as exc:
            error_details.append(f"Row {row.date}: {exc.message}")

    try:
        db.add_all(rows_to_add)
        db.flush()
        account_balance(db, user_id, account_id)
    except Exception:
        db.rollback()
        raise

    return ImportResult(
        total_parsed=len(parsed),
        imported=imported,
        duplicates=duplicates,
        errors=len(error_details),
        error_details=error_details,
        warnings=warnings,
    )


def _signed_amount(row: ParsedTransaction) -> Decimal:
    amount = quantize_money(to_money(row.amount))
    if amount == 0:
        raise ValidationError("Transaction amount must not be zero")
    if row.type == TransactionTypeEnum.INCOME:
        return abs(amount)
    if row.type == TransactionTypeEnum.EXPENSE:
        return -abs(amount)
    return amount
