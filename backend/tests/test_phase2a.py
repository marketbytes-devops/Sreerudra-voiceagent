import sqlite3
import pytest

from app.core.database import get_connection
from app.core.security import decrypt_secret, encrypt_secret, hash_api_key


def _login_with_mfa(client, email: str, password: str = "Sreerudra@2026", tenant_subdomain: str | None = None) -> str:
    payload = {"email_or_phone": email, "password": password}
    if tenant_subdomain:
        payload["tenant_subdomain"] = tenant_subdomain
    res = client.post("/api/v1/auth/login", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa_res = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa_res.status_code == 200, mfa_res.text
        return mfa_res.json()["access_token"]
    return data["access_token"]


def test_login_and_mfa_required_and_lockout(client):
    res = client.post("/api/v1/auth/login", json={"email_or_phone": "mgmt@sreerudra.in", "password": "Sreerudra@2026"})
    assert res.status_code == 200
    body = res.json()
    assert body["mfa_required"] is True
    assert body["role"] == "management"

    bad_mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": body["mfa_token"], "code": "000000"})
    assert bad_mfa.status_code == 401

    ok_mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": body["mfa_token"], "code": "123456"})
    assert ok_mfa.status_code == 200
    assert ok_mfa.json()["access_token"]

    # Front office signs in without MFA
    fo = client.post("/api/v1/auth/login", json={"email_or_phone": "devika@sreerudra.in", "password": "Sreerudra@2026"})
    assert fo.status_code == 200
    assert fo.json()["mfa_required"] is False

    # 5 wrong passwords lock the account (423)
    for attempt in range(4):
        fail = client.post("/api/v1/auth/login", json={"email_or_phone": "kiran@sreerudra.in", "password": "wrong"})
        assert fail.status_code == 401, f"attempt {attempt + 1}"
    locked = client.post("/api/v1/auth/login", json={"email_or_phone": "kiran@sreerudra.in", "password": "wrong"})
    assert locked.status_code == 423
    assert locked.json()["code"] == "ACCOUNT_LOCKED"


def test_cross_tenant_isolation(client):
    sreerudra_token = _login_with_mfa(client, "mgmt@sreerudra.in")
    ktk_token = _login_with_mfa(client, "harish@kottakkal-demo.in")

    sr_branches = client.get("/api/v1/branches", headers={"Authorization": f"Bearer {sreerudra_token}"}).json()["items"]
    ktk_branches = client.get("/api/v1/branches", headers={"Authorization": f"Bearer {ktk_token}"}).json()["items"]

    assert {b["code"] for b in sr_branches} == {"ALP", "TVM", "COK"}
    assert {b["code"] for b in ktk_branches} == {"KTK"}

    # Tenant A cannot mutate Tenant B branch
    resp = client.patch(
        "/api/v1/branches/br-ktk-main",
        headers={"Authorization": f"Bearer {sreerudra_token}"},
        json={"status": "closed"},
    )
    assert resp.status_code == 404


def test_deactivate_user_blocked_with_open_leads(client):
    mgmt_token = _login_with_mfa(client, "mgmt@sreerudra.in")

    # Devika (usr-fo-1) owns seeded open lead lead-1001 -> deactivation blocked
    res = client.patch(
        "/api/v1/users/usr-fo-1",
        headers={"Authorization": f"Bearer {mgmt_token}"},
        json={"is_active": False},
    )
    assert res.status_code == 409
    assert res.json()["code"] == "OPEN_WORK_ASSIGNED"
    assert res.json()["details"]["open_leads"] >= 1

    # Kiran (usr-mkt) owns no open leads -> deactivation allowed
    ok = client.patch(
        "/api/v1/users/usr-mkt",
        headers={"Authorization": f"Bearer {mgmt_token}"},
        json={"is_active": False},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["is_active"] is False


def test_audit_log_append_only(client, isolated_db):
    mgmt_token = _login_with_mfa(client, "mgmt@sreerudra.in")

    create_branch = client.post(
        "/api/v1/branches",
        headers={"Authorization": f"Bearer {mgmt_token}"},
        json={"name": "Thrissur", "code": "TCR", "status": "opening_soon", "opens_on": "2027-02-01"},
    )
    assert create_branch.status_code == 201

    audit = client.get("/api/v1/audit", headers={"Authorization": f"Bearer {mgmt_token}"})
    assert audit.status_code == 200
    actions = [row["action"] for row in audit.json()["items"]]
    assert "Created Branch" in actions
    assert "Signed In (MFA)" in actions

    # Direct DB UPDATE / DELETE on audit_log must fail
    conn = get_connection(str(isolated_db))
    try:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("UPDATE audit_log SET action = 'Tampered'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("DELETE FROM audit_log")
    finally:
        conn.close()


def test_fernet_secret_and_hmac_hash():
    ct = encrypt_secret("sk-live-example")
    assert ct != "sk-live-example"
    assert decrypt_secret(ct) == "sk-live-example"
    h1 = hash_api_key("web-form-secret-key")
    h2 = hash_api_key("web-form-secret-key")
    assert h1 == h2 and len(h1) == 64
