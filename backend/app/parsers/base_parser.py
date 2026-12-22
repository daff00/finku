"""Base parser data structures and parsing utilities."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from app.models.models import CategoryEnum, CurrencyEnum, TransactionTypeEnum

# ── Data Classes ──────────────────────────────────────────────────────────────

@dataclass
class ParsedTransaction:
    """
    Intermediate representation of a parsed transaction.
    Bank parsers return a list of these.
    The base class converts them to DB Transaction objects.
    """
    date: date
    amount: Decimal
    type: TransactionTypeEnum
    description: str                                # raw description from bank
    note: str = ""                                  # cleaned note
    category: CategoryEnum = CategoryEnum.OTHER
    currency: CurrencyEnum = CurrencyEnum.IDR
    running_balance: Decimal | None = None


@dataclass
class ImportResult:
    """Counts and warnings returned by the import service."""

    total_parsed: int
    imported: int
    duplicates: int
    errors: int
    error_details: list[str]
    warnings: list[str]


# ── Base Parser ───────────────────────────────────────────────────────────────

class BaseParser:
    statement_period: tuple[date, date] | None = None

    def parse(self, file_bytes: bytes) -> list[ParsedTransaction]:
        raise NotImplementedError("Subclasses must implement parse()")


# ── Shared Utilities ──────────────────────────────────────────────────────────

def safe_decimal(value: str) -> Decimal:
    if not value:
        return Decimal("0")
    
    cleaned = (
        value.strip()
        .replace("Rp", "")
        .replace("IDR", "")
        .replace("DB", "")
        .replace("CR", "")
        .replace(" ", "")
    )
    
    if not cleaned:
        return Decimal("0")

    # BCA format: 60,000.00 (comma=thousands, dot=decimal)
    # count dots and commas to determine format
    dot_count = cleaned.count(".")
    comma_count = cleaned.count(",")

    if dot_count >= 1 and comma_count >= 1:
        # has both → comma is thousands, dot is decimal
        # "60,000.00" → remove commas → "60000.00"
        cleaned = cleaned.replace(",", "")
    elif comma_count == 1:
        # only comma → might be decimal separator
        # "60,00" → "60.00"
        cleaned = cleaned.replace(",", ".")
    elif dot_count > 1:
        # multiple dots → dots are thousands separator
        # "60.000.00" → remove all dots except last
        parts = cleaned.rsplit(".", 1)
        cleaned = parts[0].replace(".", "") + "." + parts[1]

    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return Decimal("0")


def auto_categorize(description: str) -> CategoryEnum:
    """
    Auto-categorize transactions based on description keywords.
    Returns CategoryEnum.OTHER if no match found.
    """
    desc = description.upper()

    rules: list[tuple[CategoryEnum, list[str]]] = [
        (CategoryEnum.SALARY, [
            "GAJI", "SALARY", "PAYROLL", "THR", "BONUS",
        ]),
        (CategoryEnum.FOOD, [
            "GRAB FOOD", "GOFOOD", "SHOPEEFOOD", "MCDONALD", "KFC",
            "INDOMARET", "ALFAMART", "SUPERINDO", "HYPERMART",
            "KOPI", "COFFEE", "RESTO", "RESTAURANT", "CAFE",
            "WARTEG", "MAKAN",
        ]),
        (CategoryEnum.TRANSPORT, [
            "GRAB", "GOJEK", "GOCAR", "GRABCAR", "TRANSJAKARTA",
            "KRL", "MRT", "LRT", "BUSWAY", "OJEK",
            "PERTAMINA", "SHELL", "PARKIR",
        ]),
        (CategoryEnum.SHOPPING, [
            "SHOPEE", "TOKOPEDIA", "LAZADA", "BLIBLI", "ZALORA",
            "H&M", "ZARA", "UNIQLO", "STORE", "TOKO",
        ]),
        (CategoryEnum.BILLS, [
            "PLN", "PDAM", "TELKOM", "INDIHOME", "FIRSTMEDIA",
            "BPJS", "INSURANCE", "ASURANSI", "TAGIHAN",
            "NETFLIX", "SPOTIFY", "YOUTUBE",
        ]),
        (CategoryEnum.INVESTMENT, [
            "BIBIT", "AJAIB", "STOCKBIT", "IPOT",
            "SAHAM", "REKSADANA", "OBLIGASI",
            "BBCA", "BBRI", "BMRI",
        ]),
        (CategoryEnum.ENTERTAINMENT, [
            "CINEMA", "BIOSKOP", "XXI", "CGV",
            "GAME", "STEAM", "PLAYSTATION", "XBOX",
        ]),
        (CategoryEnum.HEALTH, [
            "APOTEK", "PHARMACY", "RUMAH SAKIT",
            "HOSPITAL", "KLINIK", "DOKTER", "HALODOC",
        ]),
        (CategoryEnum.EDUCATION, [
            "SEKOLAH", "UNIVERSITAS", "KAMPUS", "KULIAH",
            "COURSE", "UDEMY", "COURSERA",
        ]),
    ]

    for category, keywords in rules:
        if any(k in desc for k in keywords):
            return category

    return CategoryEnum.OTHER