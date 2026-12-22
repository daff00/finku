from decimal import Decimal

from app.core.config import settings
from app.core.time import today_in_jakarta
from app.main import app
from app.models.models import Transaction
from app.services.exchange_rate import clear_cache


def _create_account(client, name, bank="BCA", currency="IDR"):
    response = client.post(
        "/api/v1/accounts",
        json={
            "name": name,
            "bank": bank,
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": currency,
        },
    )
    assert response.status_code == 201
    return response.json()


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
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode())
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Root 1 0 R /Size {len(objects) + 1} >>\n"
        f"startxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def test_openapi_contract_contains_canonical_routes_only():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/accounts",
        "/api/v1/accounts/{account_id}/balance",
        "/api/v1/accounts/{account_id}/balance-adjustments",
        "/api/v1/transactions",
        "/api/v1/transactions/transfer",
        "/api/v1/analytics/networth",
        "/api/v1/import",
        "/api/v1/auth/login",
        "/api/v1/exchange-rate/USD",
    }
    assert expected <= paths.keys()
    assert "/api/v1/transactions/" not in paths
    assert "/api/v1/import/" not in paths
    assert "/api/v1/balances" not in paths
    assert "/api/v1/auth/refresh" not in paths


def test_auth_contract_uses_cookie_and_admin_only_registration(client):
    login = client.post(
        "/api/v1/auth/login",
        data={"username": "testuser", "password": "password"},
    )
    assert login.status_code == 200
    assert "access_token" not in login.json()
    assert "HttpOnly" in login.headers["set-cookie"]
    assert client.get("/api/v1/auth/me").status_code == 200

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

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert f"{settings.AUTH_COOKIE_NAME}=" in logout.headers["set-cookie"]
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 404


def test_account_transaction_and_idempotency_contract(client):
    account = _create_account(client, "Contract account")
    balance = client.get(f"/api/v1/accounts/{account['id']}/balance")
    assert balance.json()["balance"] == "0.00"

    payload = {
        "account_id": account["id"],
        "date": today_in_jakarta().isoformat(),
        "amount": "125000",
        "type": "INCOME",
        "category": "SALARY",
        "note": "Contract income",
    }
    headers = {"Idempotency-Key": "contract-income"}
    first = client.post(
        "/api/v1/transactions", json=payload, headers=headers
    )
    replay = client.post(
        "/api/v1/transactions", json=payload, headers=headers
    )
    assert first.status_code == 201
    assert first.json()["amount"] == "125000.00"
    assert first.json()["transfer_group_id"] is None
    assert replay.json()["id"] == first.json()["id"]

    mismatch = client.post(
        "/api/v1/transactions",
        json={**payload, "amount": "125001"},
        headers=headers,
    )
    assert mismatch.status_code == 422


def test_negative_expense_is_rejected_by_route_validation(client):
    account = _create_account(client, "Negative expense")
    response = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "date": today_in_jakarta().isoformat(),
            "amount": "-100",
            "type": "EXPENSE",
            "category": "OTHER",
        },
    )
    assert response.status_code == 422


def test_transfer_with_fee_uses_signed_rows_and_group_deletion(
    client, sample_account, sample_jago_account, db
):
    funding = client.post(
        "/api/v1/transactions",
        json={
            "account_id": sample_account["id"],
            "date": today_in_jakarta().isoformat(),
            "amount": "20000000",
            "type": "INCOME",
            "category": "OTHER",
        },
    )
    assert funding.status_code == 201
    response = client.post(
        "/api/v1/transactions/transfer",
        headers={"Idempotency-Key": "contract-transfer"},
        json={
            "from_account_id": sample_account["id"],
            "to_account_id": sample_jago_account["id"],
            "date": today_in_jakarta().isoformat(),
            "amount": "5000000",
            "fee": "10000",
            "note": "Contract transfer",
        },
    )

    assert response.status_code == 201
    rows = response.json()
    assert len(rows) == 3
    assert [row["amount"] for row in rows] == [
        "-5000000.00",
        "5000000.00",
        "-10000.00",
    ]
    group_ids = {row["transfer_group_id"] for row in rows}
    assert len(group_ids) == 1
    source = next(row for row in rows if row["amount"] == "-5000000.00")
    fee = next(row for row in rows if row["amount"] == "-10000.00")
    assert db.query(Transaction).filter(
        Transaction.idempotency_key == "contract-transfer"
    ).one().id == source["id"]
    assert client.delete(
        f"/api/v1/transactions/{fee['id']}"
    ).status_code == 409
    assert client.delete(
        f"/api/v1/transactions/{source['id']}"
    ).status_code == 204
    assert db.query(Transaction).filter(
        Transaction.transfer_group_id == next(iter(group_ids))
    ).count() == 0


def test_bca_to_cash_400000_networth_contract(client):
    bca = _create_account(client, "BCA Transfer Bug")
    cash = _create_account(client, "Cash Transfer Bug", bank="CASH")
    adjustment = client.post(
        f"/api/v1/accounts/{bca['id']}/balance-adjustments",
        json={"reported_balance": "543670.65"},
    )
    assert adjustment.status_code == 201
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": cash["id"],
            "date": today_in_jakarta().isoformat(),
            "amount": "76000",
            "type": "INCOME",
            "category": "OTHER",
        },
    )
    transfer = client.post(
        "/api/v1/transactions/transfer",
        json={
            "from_account_id": bca["id"],
            "to_account_id": cash["id"],
            "date": today_in_jakarta().isoformat(),
            "amount": "400000",
            "note": "Manual BCA to Cash",
        },
    )
    assert transfer.status_code == 201
    assert [row["amount"] for row in transfer.json()] == [
        "-400000.00",
        "400000.00",
    ]
    assert client.get(
        f"/api/v1/accounts/{bca['id']}/balance"
    ).json()["balance"] == "143670.65"
    assert client.get(
        f"/api/v1/accounts/{cash['id']}/balance"
    ).json()["balance"] == "476000.00"
    assert client.get(
        "/api/v1/analytics/networth"
    ).json()["total"] == "619670.65"


def test_usd_networth_contract(client, monkeypatch):
    async def fixed_rate(_from_currency, _to_currency):
        return Decimal("15750")

    clear_cache()
    monkeypatch.setattr(
        "app.services.exchange_rate._fetch_exchange_rate",
        fixed_rate,
    )
    usd = _create_account(client, "USD Contract", currency="USD")
    idr = _create_account(client, "IDR Contract")
    for account, amount in ((usd, "20"), (idr, "100000")):
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": account["id"],
                "date": today_in_jakarta().isoformat(),
                "amount": amount,
                "type": "INCOME",
                "category": "SALARY",
            },
        )

    response = client.get("/api/v1/analytics/networth")
    assert response.status_code == 200
    data = {item["name"]: item for item in response.json()["per_account"]}
    assert response.json()["total"] == "415000.00"
    assert data["USD Contract"]["balance"] == "20.00"
    assert data["USD Contract"]["currency"] == "USD"
    assert data["USD Contract"]["idr_balance"] == "315000.00"
    assert data["IDR Contract"]["idr_balance"] == "100000.00"


def test_import_contract_reports_overlap_warning(client, sample_account):
    form = {"account_id": str(sample_account["id"]), "bank": "BCA"}
    upload = {
        "file": ("sample.pdf", _load_bca_pdf_bytes(), "application/pdf")
    }
    first = client.post("/api/v1/import", data=form, files=upload)
    second = client.post("/api/v1/import", data=form, files=upload)

    assert first.status_code == second.status_code == 201
    assert first.json()["imported"] > 0
    assert "warnings" in first.json()
    assert second.json()["imported"] == 0
    assert second.json()["duplicates"] == first.json()["imported"]
    assert second.json()["warnings"]
