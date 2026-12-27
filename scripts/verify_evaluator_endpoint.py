#!/usr/bin/env python
"""Live acceptance probe for the Kaggle-served 7B evaluator endpoint.

Usage:  python -I scripts/verify_evaluator_endpoint.py <BASE_URL e.g. https://xxx.trycloudflare.com/v1>
Reads LLM_EVALUATOR_API_KEY from backend/.env (never printed). Exits non-zero on any failure.
Checks: (1) a bad key is rejected 401/403, (2) /v1/models reports courtly-evaluator-7b,
(3) a real criterion classification returns a valid label with latency.
"""
import sys, os, io, re, json, time, urllib.request, urllib.error

if len(sys.argv) < 2:
    print("FAIL: pass the tunnel base URL (…/v1)"); sys.exit(2)
BASE = sys.argv[1].strip().rstrip("/")
if not BASE.endswith("/v1"):
    BASE = BASE + "/v1"
MODEL = "courtly-evaluator-7b"

ENV = os.path.join(os.path.dirname(__file__), "..", "backend", ".env")
KEY = None
for ln in io.open(ENV, encoding="utf-8"):
    m = re.match(r"\s*LLM_EVALUATOR_API_KEY\s*=\s*(.+?)\s*$", ln)
    if m: KEY = m.group(1)
if not KEY:
    print("FAIL: LLM_EVALUATOR_API_KEY not found in backend/.env"); sys.exit(2)

def call(path, key, payload=None, timeout=60):
    url = BASE + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Authorization", "Bearer " + key)
    if data: req.add_header("Content-Type", "application/json")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode(), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300], time.time() - t0
    except Exception as e:
        return None, f"{type(e).__name__}: {e}", time.time() - t0

ok = True
st, _, _ = call("/models", "wrong-key-" + os.urandom(4).hex())
auth_ok = st in (401, 403)
print(f"[1] bad-key /models -> HTTP {st}  ({'PASS: rejected' if auth_ok else 'FAIL: not rejected'})")
ok &= auth_ok

st, body, _ = call("/models", KEY)
id_ok = False
try:
    ids = [m.get("id") for m in json.loads(body).get("data", [])]
    id_ok = (st == 200 and MODEL in ids)
    print(f"[2] auth /models -> HTTP {st}  ids={ids}  ({'PASS' if id_ok else 'FAIL'})")
except Exception:
    print(f"[2] auth /models -> HTTP {st}  body={body[:160]}  (FAIL: unparseable)")
ok &= id_ok

prompt = ("You are a strict legal advocacy evaluator. For the criterion 'evidence_grounding', "
          "classify the student's performance as one of: strong, adequate, weak, absent. "
          "Student statement: 'As shown in Exhibit B, the signed contract dated 12 March proves the breach.' "
          "Respond with ONLY a JSON object: {\"criterion\":\"evidence_grounding\",\"label\":\"<one of the four>\"}.")
st, body, dt = call("/chat/completions", KEY,
    {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 64}, timeout=120)
infer_ok = False
try:
    content = json.loads(body)["choices"][0]["message"]["content"]
    mm = re.search(r'"label"\s*:\s*"([a-zA-Z]+)"', content)
    label = mm.group(1).lower() if mm else None
    infer_ok = (st == 200 and label in ("strong", "adequate", "weak", "absent"))
    print(f"[3] chat/completions -> HTTP {st}  latency={dt:.2f}s  label={label}  ({'PASS' if infer_ok else 'FAIL'})")
except Exception:
    print(f"[3] chat/completions -> HTTP {st}  latency={dt:.2f}s  body={body[:200]}  (FAIL)")
ok &= infer_ok

print("RESULT:", "ALL PASS - safe to set EVALUATOR_MODE=criterion_7b" if ok else "FAIL - do NOT activate criterion_7b")
sys.exit(0 if ok else 1)
