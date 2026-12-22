"""Bounded black-box security probe for an isolated, loopback Courtly instance.

Usage (never point this at the demo database):

    python scripts/phase8s2_security_probe.py --launch            # isolated server + probe
    python scripts/phase8s2_security_probe.py --base http://127.0.0.1:8099

``--launch`` starts a private uvicorn process with a throw-away SQLite database, a random
signing key and the offline mock model, probes it, and stops only that process. Requests are
refused for any host other than loopback. Each line reports SECURE or VULNERABLE.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import secrets
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from http.cookiejar import DefaultCookiePolicy
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ORIGIN = "http://127.0.0.1:3000"
EVIL = "https://attacker.invalid"
PASSWORD = f"Probe-{secrets.token_hex(8)}"
BACKEND = Path(__file__).resolve().parents[1]
API = "/api/v1"
results: list[tuple[str, bool, str]] = []
anon = httpx.Client(timeout=60)  # pooled, so connection setup does not distort timings


def record(name: str, secure: bool, evidence: str) -> None:
    results.append((name, secure, evidence))
    print(f"[{'SECURE    ' if secure else 'VULNERABLE'}] {name}: {evidence}", flush=True)


class Browser:
    """Minimal cookie + CSRF client that behaves like the Courtly frontend."""

    def __init__(self, base: str):
        self.http = httpx.Client(base_url=base, timeout=60)
        self.csrf = ""

    def login(self, email: str, password: str = PASSWORD) -> httpx.Response:
        response = self.http.post(
            f"{API}/auth/login", json={"email": email, "password": password}, headers={"Origin": ORIGIN}
        )
        if response.status_code == 200:
            self.csrf = self.http.get(f"{API}/auth/csrf").json()["csrf_token"]
        return response

    @property
    def cookie(self) -> str:
        return self.http.cookies.get("courtly_session") or ""

    def send(self, method: str, path: str, **kwargs) -> httpx.Response:
        headers = {"Origin": ORIGIN, "X-CSRF-Token": self.csrf, **kwargs.pop("headers", {})}
        return self.http.request(method, API + path, headers=headers, **kwargs)


def register(base: str, prefix: str) -> str:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@courtly.dev"
    response = anon.post(
        f"{base}{API}/auth/register", json={"email": email, "password": PASSWORD, "full_name": prefix.title()}, timeout=30
    )
    response.raise_for_status()
    return email


def replay(base: str, cookie: str) -> int:
    return anon.get(f"{base}{API}/auth/me", headers={"Cookie": f"courtly_session={cookie}"}).status_code


def probe(base: str) -> None:
    anon.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=[]))
    owner_email, stranger_email = register(base, "student_a"), register(base, "student_b")
    owner, stranger = Browser(base), Browser(base)
    owner.login(owner_email)
    stranger.login(stranger_email)

    # --- Object-level authorization -------------------------------------------------
    hearing = owner.send("POST", "/sessions", json={"case_slug": "contract_breach_demo"}).json()["id"]
    owner.send("POST", f"/sessions/{hearing}/turns", json={"text": "Private submission by Student A."})
    bola = [
        ("GET", ""), ("GET", "/turns"), ("GET", "/objections"), ("GET", "/evidence"), ("GET", "/context"),
        ("GET", "/report"), ("GET", "/client-consultation"), ("POST", "/complete"), ("POST", "/advance"),
        ("POST", "/turns"), ("POST", "/objections"), ("POST", "/evidence"), ("POST", "/appeal"),
        ("POST", "/client-consultation"), ("POST", "/orchestrate"), ("POST", "/judge/respond"),
        ("POST", "/opposing-counsel/respond"), ("POST", "/witness/respond"), ("POST", "/transcribe"),
        ("POST", "/objections/1/evaluate"),
    ]
    bodies = {
        "/turns": {"text": "x"}, "/objections": {"objection_type": "hearsay", "grounds": "x"},
        "/evidence": {"evidence_id": "doc-1"}, "/appeal": {"reason": "x"},
        "/client-consultation": {"request_id": str(uuid.uuid4()), "question": "What happened?"},
    }
    leaks = []
    for method, suffix in bola:
        kwargs = {"json": bodies[suffix]} if method == "POST" and suffix in bodies else {}
        status = stranger.send(method, f"/sessions/{hearing}{suffix}", **kwargs).status_code
        if status != 404:
            leaks.append(f"{method} {suffix or '/'}={status}")
    record("BOLA/IDOR: Student B against Student A's hearing", not leaks, f"{len(bola)} routes; leaks={leaks}")

    # --- Function-level authorization ----------------------------------------------
    admin_routes = [
        ("GET", "/admin/dashboard"), ("GET", "/admin/users"), ("GET", "/admin/cases"), ("GET", "/admin/sessions"),
        ("GET", "/admin/certificates"), ("GET", "/admin/appeals"), ("POST", "/admin/appeals/1/resolve"),
        ("PUT", "/admin/users/1/subscription"), ("POST", "/admin/subscriptions/demo-activation"),
        ("GET", "/rag/status"), ("POST", "/rag/admin/seed"), ("POST", "/rag/admin/ingest"),
        ("DELETE", "/rag/admin/documents/x"),
    ]
    wrong = []
    for method, path in admin_routes:
        body = {"json": {"tier": "pro", "decision": "upheld", "document_id": "x", "title": "x", "text": "x"}} if method != "GET" else {}
        learner_status = stranger.send(method, path, **body).status_code
        anonymous_status = anon.request(method, base + API + path, **body).status_code
        if learner_status != 403 or anonymous_status != 401:
            wrong.append(f"{method} {path} learner={learner_status} anon={anonymous_status}")
    record("BFLA: learner/anonymous against admin functions", not wrong, f"{len(admin_routes)} routes; wrong={wrong}")

    # --- Mass assignment, score and certificate tampering ----------------------------
    owner.send("PUT", "/auth/me", json={"full_name": "Student A", "role": "admin", "id": 1, "tier": "pro"})
    me = owner.send("GET", "/auth/me").json()
    tier = owner.send("GET", "/subscriptions/me").json()["tier"]
    record("Mass assignment of role/subscription", me["role"] == "learner" and tier == "free", f"role={me['role']} tier={tier}")
    tamper = owner.send("POST", f"/sessions/{hearing}/complete", json={"overall_score": 100, "passed": True}).status_code
    claim = owner.send("POST", "/certificates/claim").status_code
    record("Evaluator score tampering / certificate claim", tamper == 422 and claim == 403, f"complete+scores={tamper} claim={claim}")

    # --- Tokens -------------------------------------------------------------------
    def b64(value: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

    unsigned = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64({'sub': '1', 'exp': int(time.time()) + 999})}."
    none_status = anon.get(f"{base}{API}/auth/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code
    record("JWT alg=none forgery", none_status == 401, f"status={none_status}")

    # --- Injection and CORS ---------------------------------------------------------
    injected = [
        anon.get(f"{base}{API}/certificates/' OR '1'='1").status_code,
        anon.get(f"{base}{API}/simulations/x' UNION SELECT password_hash FROM users--").status_code,
        anon.get(f"{base}{API}/simulations/..%2f..%2fcourtly.db").status_code,
    ]
    record("SQL injection / path traversal in path parameters", set(injected) == {404}, f"statuses={injected}")
    cors = anon.get(f"{base}{API}/simulations", headers={"Origin": EVIL}).headers.get("access-control-allow-origin")
    record("CORS grant to hostile origin", cors is None, f"allow-origin={cors}")
    csrf = owner.http.put(f"{API}/auth/me", json={"full_name": "csrf"}, headers={"Origin": EVIL}).status_code
    record("CSRF on cookie-authenticated mutation", csrf == 403, f"status={csrf}")

    # --- Session fixation across accounts --------------------------------------------
    shared = Browser(base)
    shared.login(owner_email)
    first_cookie = shared.cookie
    shared.login(stranger_email)
    status = replay(base, first_cookie)
    record("Previous account's session revoked when another account signs in", status == 401, f"replayed old cookie={status}")

    # --- Login CSRF: a cross-site form post that silently swaps the victim's session ------
    forced = anon.post(f"{base}{API}/auth/guest", headers={"Origin": EVIL})
    record("Login CSRF via cross-site guest creation", forced.status_code == 403, f"status={forced.status_code} set-cookie={'set-cookie' in forced.headers}")

    # --- Password change must terminate other access -----------------------------------
    victim_email = register(base, "victim")
    victim, thief = Browser(base), Browser(base)
    victim.login(victim_email)
    thief.login(victim_email)
    token = anon.post(f"{base}{API}/auth/login", json={"email": victim_email, "password": PASSWORD}).json()["access_token"]
    bearer = {"Authorization": f"Bearer {token}"}
    changed = victim.send("POST", "/auth/me/password", json={"current_password": PASSWORD, "new_password": PASSWORD + "-new"}).status_code
    stolen, stolen_bearer = replay(base, thief.cookie), anon.get(f"{base}{API}/auth/me", headers=bearer).status_code
    own = victim.send("GET", "/auth/me").status_code
    record("Other cookie sessions revoked by password change", changed == 204 and stolen == 401 and own == 200, f"stolen cookie={stolen} own={own}")
    record("Bearer tokens revoked by password change", stolen_bearer == 401, f"stolen bearer={stolen_bearer}")
    token = anon.post(f"{base}{API}/auth/login", json={"email": stranger_email, "password": PASSWORD}).json()["access_token"]
    bearer = {"Authorization": f"Bearer {token}"}
    anon.post(f"{base}{API}/auth/logout", headers=bearer)
    after = anon.get(f"{base}{API}/auth/me", headers=bearer).status_code
    record("Bearer token revoked by logout", after == 401, f"token after logout={after}")
    guesses = [
        victim.send("POST", "/auth/me/password", json={"current_password": f"guess-{i}", "new_password": "Long-Enough-123"}).status_code
        for i in range(8)
    ]
    record("Current-password guessing is throttled", 429 in guesses, f"statuses={guesses}")

    # --- Account enumeration by response time ------------------------------------------
    def timing(email: str) -> float:
        started = time.perf_counter()
        anon.post(f"{base}{API}/auth/login", json={"email": email, "password": "wrong-password"})
        return (time.perf_counter() - started) * 1000

    known = statistics.median(timing(owner_email) for _ in range(4))
    unknown = statistics.median(timing(f"nobody_{i}@courtly.dev") for i in range(4))
    ratio = max(known, unknown) / max(0.1, min(known, unknown))
    record("Account enumeration through login timing", ratio < 1.6, f"known={known:.0f}ms unknown={unknown:.0f}ms ratio={ratio:.1f}")

    # --- Input handling ---------------------------------------------------------------
    echo = anon.post(f"{base}{API}/auth/register", json={"email": "bad", "password": "short7!", "full_name": "x"})
    record("Submitted password echoed in validation error", "short7!" not in echo.text, f"status={echo.status_code} echoed={'short7!' in echo.text}")
    weak = anon.post(
        f"{base}{API}/auth/register", json={"email": f"weak_{uuid.uuid4().hex[:6]}@courtly.dev", "password": "password123", "full_name": "x"}, timeout=30
    ).status_code
    record("Common password accepted at registration", weak == 422, f"password123 -> {weak}")
    big = anon.post(f"{base}{API}/auth/login", content=b'{"email":"' + b"a" * (5 * 1024 * 1024) + b'"}', headers={"Content-Type": "application/json"}).status_code
    record("5 MB JSON body rejected before parsing", big == 413, f"status={big}")
    host = anon.get(f"{base}{API}/health", headers={"Host": "attacker.invalid"}).status_code
    record("Unrecognised Host header rejected", host == 400, f"status={host}")

    # --- Media: an ffconcat script disguised as WebM would make FFmpeg open other local files -----
    playlist = b"ffconcat version 1.0\nfile another-local-file.wav\n"
    media = owner.send("POST", "/voice/calibrate", content=playlist, headers={"Content-Type": "audio/webm"})
    record("Upload content checked against declared audio type", media.status_code == 415, f"ffconcat script as audio/webm -> {media.status_code}")

    # --- Rate limits: evaluation protected, normal reads unaffected ------------------------
    evaluations = [owner.send("POST", f"/sessions/{hearing}/complete").status_code for _ in range(14)]
    record("Evaluation endpoint rate limited", 429 in evaluations, f"14 calls -> {sorted(set(evaluations))}")
    reads = [owner.send("GET", f"/sessions/{hearing}").status_code for _ in range(14)]
    record("Normal session reads not blocked by the evaluation limit", set(reads) == {200}, f"14 reads -> {sorted(set(reads))}")

    # --- Proxy header spoofing (launch mode trusts 127.0.0.1 as the proxy) ------------------
    # A proxy that appends yields "<client supplied>, <real client>". Rotating the first value
    # must not give an attacker a fresh rate-limit bucket.
    spoofed = [
        anon.post(
            f"{base}{API}/auth/guest", json={},
            headers={"X-Forwarded-For": f"203.0.113.{index}, 198.51.100.7"},
        ).status_code
        for index in range(7)
    ]
    record("X-Forwarded-For spoofing cannot bypass IP limits", 429 in spoofed, f"7 guests -> {spoofed}")

    headers = anon.get(f"{base}{API}/health").headers
    record("API responses carry a restrictive CSP", "default-src 'none'" in headers.get("content-security-policy", ""), headers.get("content-security-policy", "absent"))
    leaked = anon.get(f"{base}{API}/health").headers.get("server")
    print(f"[INFO      ] server header={leaked}")


def launch() -> tuple[subprocess.Popen, str, Path]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    folder = Path(tempfile.mkdtemp(prefix="courtly-8s2-probe-"))
    environment = {
        **os.environ,
        "COURTLY_ENV": "development",
        "DATABASE_URL": f"sqlite:///{(folder / 'probe.sqlite').as_posix()}",
        "VECTOR_STORE_PATH": str(folder / "rag.sqlite"),
        "SECURITY_AUDIT_LOG_PATH": str(folder / "security-audit.log"),
        "JWT_SECRET": secrets.token_hex(32),
        "LLM_PROVIDER": "mock",
        "RAG_ENABLED": "false",
        "CORS_ORIGINS": ORIGIN,
        "TRUSTED_PROXY_IPS": "127.0.0.1",
    }
    log = open(folder / "server.log", "w", encoding="utf-8")  # noqa: SIM115 - owned by the child process
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--no-proxy-headers"],
        cwd=BACKEND, env=environment, stdout=log, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            if httpx.get(f"{base}{API}/health", timeout=2).status_code == 200:
                return process, base, folder
        except httpx.HTTPError:
            time.sleep(0.5)
        if process.poll() is not None:
            break
    process.terminate()
    raise SystemExit(f"Isolated server did not start; see {folder / 'server.log'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--launch", action="store_true")
    target.add_argument("--base")
    arguments = parser.parse_args()
    process = None
    if arguments.launch:
        process, base, folder = launch()
        print(f"Isolated instance {base}; files in {folder}")
    else:
        base = arguments.base.rstrip("/")
        if urlsplit(base).hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise SystemExit("Refusing to probe a non-loopback host.")
    try:
        probe(base)
    finally:
        if process is not None:
            process.terminate()
            process.wait(timeout=15)
    failures = [name for name, secure, _ in results if not secure]
    print(f"\n{len(results) - len(failures)}/{len(results)} checks secure; {len(failures)} vulnerable.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
