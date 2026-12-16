#!/usr/bin/env python3
"""Prueba automatizada end-to-end contra PrestaLab desplegado en AWS (CloudFront + RDS PostgreSQL).
No requiere librerías externas (solo biblioteca estándar de Python 3.10+).
Uso: python tests/smoke_test_aws.py [https://d3m9xgdl76phz5.cloudfront.net]
"""
import base64
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://d3m9xgdl76phz5.cloudfront.net").rstrip("/")


def req(method: str, path: str, body=None, token=None):
    headers = {"Accept": "application/json", "Origin": BASE}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except Exception:
            return exc.code, raw


def main():
    print(f"Ejecutando smoke test E3 contra {BASE} ...")

    # 1. Health check y motor PostgreSQL
    st, health = req("GET", "/api/health")
    assert st == 200 and health.get("database") == "connected", f"Health falló: {st} {health}"
    print(f"[OK] /api/health -> {health}")

    # 2. Catálogo de 5 carreras
    st, careers = req("GET", "/api/careers")
    assert st == 200 and len(careers) == 5, f"Carreras esperadas=5, obtenidas={len(careers)}"
    print(f"[OK] /api/careers -> {[c['slug'] for c in careers]}")

    # 3. Inicio de sesión demo (estudiante y administrador)
    st_s, stu = req("POST", "/api/auth/demo-login", {"role": "student", "career_slug": "software"})
    st_a, adm = req("POST", "/api/auth/demo-login", {"role": "admin", "career_slug": "software"})
    assert st_s == 200 and st_a == 200
    stu_tok, adm_tok = stu["access_token"], adm["access_token"]
    print("[OK] /api/auth/demo-login -> JWT estudiante y administrador válidos")

    # 4. Equipos disponibles y bloqueo a administradores (403)
    st, eqs = req("GET", "/api/equipment", token=stu_tok)
    assert st == 200 and len(eqs) >= 5
    target = next(e for e in eqs if e["available_quantity"] > 0)
    orig_qty = target["available_quantity"]
    ret_date = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S")

    st_ab, _ = req("POST", "/api/loans", {
        "equipment_id": target["id"], "quantity": 1,
        "expected_return_date": ret_date, "purpose": "Test bloqueo admin"
    }, token=adm_tok)
    assert st_ab == 403, f"Se esperaba 403 para admin, se obtuvo {st_ab}"
    print("[OK] Bloqueo préstamo a administrador -> HTTP 403")

    # 5. Solicitud con código QR, bloqueo sin QR (400), confirmación QR (200) y devolución (200)
    st_l, loan = req("POST", "/api/loans", {
        "equipment_id": target["id"], "quantity": 1,
        "expected_return_date": ret_date, "purpose": "Smoke test CI/CD AWS"
    }, token=stu_tok)
    assert st_l in (200, 201) and loan.get("pickup_code")
    loan_id, pickup_code = loan["id"], loan["pickup_code"]
    print(f"[OK] Reserva QR creada -> id={loan_id}, pickup_code={pickup_code}")

    st_da, _ = req("PUT", f"/api/loans/{loan_id}/status", {"status": "APROBADO"}, token=adm_tok)
    assert st_da == 400, f"Aprobación directa sin QR debió retornar 400, retornó {st_da}"
    print("[OK] Bloqueo aprobación directa sin QR -> HTTP 400")

    st_qr, qr_res = req("POST", f"/api/loans/pickup/{pickup_code}/confirm", {"checkout_notes": "Smoke test"}, token=adm_tok)
    assert st_qr == 200 and qr_res.get("status") == "APROBADO"
    print("[OK] Confirmación presencial por QR -> APROBADO")

    st_ret, ret_res = req("PUT", f"/api/loans/{loan_id}/return", {
        "return_rating": 5, "return_comments": "Smoke test automatizado OK",
        "admin_notes": "OK", "return_photo_url": None,
        "update_student_status": None, "suspension_reason": None
    }, token=adm_tok)
    assert st_ret == 200 and ret_res.get("status") == "DEVUELTO"
    st_eq2, eqs2 = req("GET", "/api/equipment", token=stu_tok)
    after_qty = next(e["available_quantity"] for e in eqs2 if e["id"] == target["id"])
    assert after_qty == orig_qty, f"Stock no restaurado: {orig_qty} != {after_qty}"
    print(f"[OK] Devolución PostgreSQL -> DEVUELTO (stock restaurado {orig_qty} -> {after_qty})")

    # 6. WebSocket seguro (wss://)
    host = urlparse(BASE).hostname
    ws_key = base64.b64encode(os.urandom(16)).decode()
    ctx = ssl.create_default_context()
    with ctx.wrap_socket(socket.create_connection((host, 443), timeout=15), server_hostname=host) as sock:
        sock.sendall((
            f"GET /api/ws?token={stu_tok} HTTP/1.1
"
            f"Host: {host}
Origin: {BASE}
"
            f"Upgrade: websocket
Connection: Upgrade
"
            f"Sec-WebSocket-Key: {ws_key}
Sec-WebSocket-Version: 13

"
        ).encode())
        first_line = sock.recv(512).decode("utf-8", errors="replace").split("
")[0]
    assert "101" in first_line, f"Handshake WSS falló: {first_line}"
    print(f"[OK] WebSocket seguro -> {first_line}")
    print("\nTODOS LOS SMOKE TESTS E3 PASARON CORRECTAMENTE.")


if __name__ == "__main__":
    main()
