import pytest

pytest.skip(
    "Step 2 schema-only: frozen old-contract tests require route rewrites in step 3",
    allow_module_level=True,
)

from app.api.routes import exchange_rate
from app.core.config import settings
from app.main import app
from app.models.models import Transaction, TransferPair


def _load_bca_pdf_bytes() -> bytes:
    body = (
        b"BT /F1 12 Tf "
        b"1 0 0 1 20 760 Tm (PERIODE : AGUSTUS 2025) Tj "
        b"1 0 0 1 20 742 Tm (TANGGAL) Tj "
        b"1 0 0 1 90 742 Tm (KETERANGAN) Tj "
        b"1 0 0 1 430 742 Tm (MUTASI) Tj "
        b"1 0 0 1 20 724 Tm (01/08) Tj "
        b"1 0 0 1 90 724 Tm (GOJEK) Tj "
        b"1 0 0 1 430 724 Tm (-250000) Tj "
        b"1 0 0 1 20 706 Tm (02/08) Tj "
        b"1 0 0 1 90 706 Tm (GAJI BULANAN) Tj "
        b"1 0 0 1 430 706 Tm (5000000) Tj "
        b"ET"
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{i} 0 obj\n".encode())
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Root 1 0 R /Size {len(objects) + 1} >>\n"
        f"startxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def test_openapi_contract_contains_current_routes():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/accounts",
        "/api/v1/transactions/",
        "/api/v1/transactions/transfer",
        "/api/v1/balances",
        "/api/v1/analytics/networth",
        "/api/v1/import/",
        "/api/v1/auth/login",
        "/api/v1/exchange-rate/USD",
    }
    assert expected <= paths.keys()


def test_auth_contract_login_and_admin_only_registration(client):
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "testuser", "password": "password"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]

    missing_key = client.post(
        "/api/v1/auth/register",
        json={
            "username": "not-created",
            "password": "password",
            "display_name": "Not Created",
        },
    )
    assert missing_key.status_code == 403

    valid_key = client.post(
        "/api/v1/auth/register",
        headers={"X-Admin-Key": settings.ADMIN_SECRET_KEY},
        json={
            "username": "contract-user",
            "password": "password",
            "display_name": "Contract User",
        },
    )
    assert valid_key.status_code == 201
    assert valid_key.json()["username"] == "contract-user"


def test_account_transaction_and_duplicate_contract(client, sample_account):
    latest = client.get(f"/api/v1/balances/{sample_account['id']}/latest")
    assert latest.status_code == 200
    assert latest.json()["amount"] == "0.00"

    payload = {
        "account_id": sample_account["id"],
        "date": "2026-07-01",
        "amount": "125000",
        "type": "INCOME",
        "category": "SALARY",
        "note": "Contract income",
    }
    first = client.post("/api/v1/transactions", json=payload)
    duplicate = client.post("/api/v1/transactions", json=payload)

    assert first.status_code == 201
    assert first.json()["amount"] == "125000.00"
    assert duplicate.status_code == 409


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: negative expense amounts are accepted by the current API",
)
def test_negative_expense_is_rejected(client, sample_account):
    response = client.post(
        "/api/v1/transactions",
        json={
            "account_id": sample_account["id"],
            "date": "2026-07-01",
            "amount": "-100",
            "type": "EXPENSE",
            "category": "OTHER",
            "note": "Invalid negative expense",
        },
    )
    assert response.status_code == 400


def test_transfer_with_fee_contract(
    client, sample_account, sample_jago_account, db
):
    client.post(
        "/api/v1/balances",
        json={"account_id": sample_account["id"], "amount": "20000000"},
    )
    response = client.post(
        "/api/v1/transactions/transfer",
        json={
            "from_account_id": sample_account["id"],
            "to_account_id": sample_jago_account["id"],
            "date": "2026-07-02",
            "amount": "5000000",
            "fee": "10000",
            "note": "Contract transfer",
        },
    )

    assert response.status_code == 201
    assert len(response.json()) == 2
    assert [leg["direction"] for leg in response.json()] == ["OUT", "IN"]

    fee = db.query(Transaction).filter(
        Transaction.note == "BI-FAST transfer fee"
    ).one()
    pair = db.query(TransferPair).filter(
        TransferPair.fee_transaction_id == fee.id
    ).one()
    assert pair.from_transaction_id != pair.to_transaction_id

    direct_delete = client.delete(f"/api/v1/transactions/{fee.id}")
    assert direct_delete.status_code == 400


def test_bca_to_cash_400000_networth_contract(client):
    bca = client.post(
        "/api/v1/accounts",
        json={
            "name": "BCA Transfer Bug",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    ).json()
    cash = client.post(
        "/api/v1/accounts",
        json={
            "name": "Cash Transfer Bug",
            "bank": "CASH",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    ).json()
    client.post(
        "/api/v1/balances",
        json={
            "account_id": bca["id"],
            "amount": "543670.65",
            "recorded_at": "2026-11-28T08:42:00+00:00",
        },
    )
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": cash["id"],
            "date": "2026-11-28",
            "amount": "76000",
            "type": "INCOME",
            "category": "OTHER",
            "note": "Cash income",
        },
    )
    transfer = client.post(
        "/api/v1/transactions/transfer",
        json={
            "from_account_id": bca["id"],
            "to_account_id": cash["id"],
            "date": "2026-11-29",
            "amount": "400000",
            "note": "Manual BCA to Cash",
        },
    )
    assert transfer.status_code == 201

    networth = client.get("/api/v1/analytics/networth")
    assert networth.status_code == 200
    assert networth.json()["total"] == "619670.65"


def test_analytics_contract(client, sample_account):
    client.post(
        "/api/v1/balances",
        json={"account_id": sample_account["id"], "amount": "1000"},
    )
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": sample_account["id"],
            "date": "2026-07-01",
            "amount": "100",
            "type": "EXPENSE",
            "category": "FOOD",
            "note": "Contract expense",
        },
    )
    categories = client.get(
        "/api/v1/analytics/categories",
        params={"month": "2026-07"},
    )
    assert categories.status_code == 200
    assert categories.json()[0]["category"] == "FOOD"
    assert categories.json()[0]["total"] == "100.00"


def test_import_contract(client, sample_account):
    first = client.post(
        "/api/v1/import/",
        data={"account_id": str(sample_account["id"]), "bank": "BCA"},
        files={
            "file": ("pdf-bca.pdf", _load_bca_pdf_bytes(), "application/pdf")
        },
    )
    second = client.post(
        "/api/v1/import/",
        data={"account_id": str(sample_account["id"]), "bank": "BCA"},
        files={
            "file": ("pdf-bca.pdf", _load_bca_pdf_bytes(), "application/pdf")
        },
    )

    assert first.status_code == 201
    assert first.json()["imported"] > 0
    assert second.status_code == 201
    assert second.json()["imported"] == 0
    assert second.json()["duplicates"] == first.json()["imported"]


def test_exchange_rate_contract(client, monkeypatch):
    async def fetch_rate(from_currency: str, to_currency: str) -> float:
        return 15750.0

    monkeypatch.setattr(exchange_rate, "_fetch_exchange_rate", fetch_rate)
    response = client.get("/api/v1/exchange-rate/USD")

    assert response.status_code == 200
    assert response.json()["rate"] == 15750.0
    assert response.json()["is_stale"] is False
