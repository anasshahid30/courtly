#!/usr/bin/env python
# ============================================================================
# Courtly — LOCAL 7B evaluator service (loopback, authenticated, OpenAI-compatible)
#
# Serves the dedicated fine-tuned evaluator (`courtly-evaluator-7b`) on this
# laptop, replacing the temporary Kaggle tunnel. It is the EXACT accepted
# inference path: NF4 4-bit base (pre-quantized checkpoint) + fp16 LoRA adapter,
# greedy decode, schema-constrained to the trained per-criterion contract.
#
# Design for 4 GB VRAM + ~12 GB RAM (sequential 3B/7B scheduling):
#   * The model is LAZY-loaded on first evaluation request and UNLOADED after an
#     idle timeout, so the local 3B (Ollama) owns the GPU during hearings and the
#     7B owns it only during evaluation.
#   * Before loading, the 3B is asked to unload (Ollama keep_alive:0) to free VRAM.
#   * Loads the PRE-QUANTIZED NF4 checkpoint directly (no 15 GB fp16 RAM spike).
#
# Security: binds 127.0.0.1 only; bearer auth from COURTLY_EVALUATOR_API_KEY;
# the key is never logged; a client that requests schema-constrained output and
# cannot be served it gets HTTP 503 (never silent unconstrained drift).
# ============================================================================
import os, sys, glob, json, time, hashlib, threading, secrets, logging, gc
from contextlib import contextmanager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("local-7b")

# ---- paths / config (all overridable via env) ------------------------------
ROOT = os.environ.get("COURTLY_LOCAL_EVAL_DIR", os.path.expanduser("~/courtly-local-eval"))
MODEL_DIR = os.environ.get("COURTLY_NF4_DIR", os.path.join(ROOT, "models", "qwen25-7b-nf4"))
ADAPTER_DIR = os.environ.get("COURTLY_ADAPTER_DIR", os.path.join(ROOT, "models", "adapter"))
ADAPTER_SHA = "8ba1919a1e7ca8c6d4fd420007d79cb9c40af9eacd4c1a039786ee8d26abd2b3"
MODEL_NAME = "courtly-evaluator-7b"
HOST = "127.0.0.1"
PORT = int(os.environ.get("COURTLY_EVALUATOR_PORT", "8100"))
IDLE_UNLOAD_S = float(os.environ.get("COURTLY_7B_IDLE_UNLOAD_S", "60"))
# Safety cap so a crashed/aborted worker that never releases its lease cannot
# pin the 7B resident forever and starve the 3B. Generous: a full 8-criterion
# evaluation on this GPU runs well under this.
LEASE_TTL_S = float(os.environ.get("COURTLY_7B_LEASE_TTL_S", "1800"))
OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_3B = os.environ.get("COURTLY_3B_MODEL", "courtly-simulation-3b")
API_KEY = os.environ.get("COURTLY_EVALUATOR_API_KEY", "")
if not API_KEY or len(API_KEY) < 16:
    log.error("COURTLY_EVALUATOR_API_KEY missing or <16 chars. Set it (the launcher generates one). Refusing to start.")
    sys.exit(2)

import torch
from fastapi import FastAPI, Request, HTTPException
import uvicorn

# ---- integrity gate (fail closed) ------------------------------------------
def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()

def _verify_artifacts():
    cfg = os.path.join(MODEL_DIR, "config.json")
    if not os.path.exists(cfg):
        raise SystemExit(f"NF4 checkpoint not found at {MODEL_DIR} (run kaggle_quantize_save then download it there).")
    ast = os.path.join(ADAPTER_DIR, "adapter_model.safetensors")
    if not os.path.exists(ast):
        raise SystemExit(f"adapter not found at {ADAPTER_DIR}")
    got = _sha(ast)
    if got != ADAPTER_SHA:
        raise SystemExit(f"FAIL-CLOSED: adapter sha256 {got} != {ADAPTER_SHA}")
    acfg = json.load(open(os.path.join(ADAPTER_DIR, "adapter_config.json")))
    if acfg.get("base_model_name_or_path") != "Qwen/Qwen2.5-7B-Instruct":
        raise SystemExit("adapter base mismatch: " + str(acfg.get("base_model_name_or_path")))
    log.info("artifacts verified: NF4 checkpoint + adapter sha256 OK")

# ---- lazy model lifecycle --------------------------------------------------
_LOCK = threading.Lock()         # serialises generation (single GPU)
_LOAD_LOCK = threading.Lock()
_ACTIVE_LOCK = threading.Lock()  # guards the in-flight request count and job leases
_STATE = {"model": None, "tok": None, "last_used": 0.0, "loading": False, "device": None, "peak_vram_mib": 0}
# Explicit lifecycle tracking (NOT a bare timeout): the 7B is never unloaded
# while a generation is in flight or while any evaluation job holds a lease.
_STATE["active_requests"] = 0    # generations currently executing
_STATE["leases"] = {}            # lease_id -> expiry epoch; a running job pins the model
_PARSER_CACHE = {}


def _is_pinned() -> bool:
    """True while any generation is in flight or any evaluation job holds a
    (non-expired) lease. Expired leases are reaped here so a crashed worker that
    never released cannot pin the model past the TTL safety cap."""
    with _ACTIVE_LOCK:
        if _STATE["active_requests"] > 0:
            return True
        now = time.time()
        for lid in [k for k, exp in _STATE["leases"].items() if exp < now]:
            _STATE["leases"].pop(lid, None)
            log.info("evaluation lease %s expired (TTL cap); no longer pinning the 7B", lid)
        return bool(_STATE["leases"])


@contextmanager
def _in_flight():
    """Mark a generation as active so the idle reaper never unloads mid-request,
    even in the brief window between generations within one evaluation job."""
    with _ACTIVE_LOCK:
        _STATE["active_requests"] += 1
        _STATE["last_used"] = time.time()
    try:
        yield
    finally:
        with _ACTIVE_LOCK:
            _STATE["active_requests"] = max(0, _STATE["active_requests"] - 1)
            _STATE["last_used"] = time.time()

def _ollama_release_3b():
    """Ask Ollama to unload the 3B so the 7B has VRAM (best-effort)."""
    try:
        import urllib.request
        body = json.dumps({"model": OLLAMA_3B, "keep_alive": 0, "prompt": ""}).encode()
        req = urllib.request.Request(f"{OLLAMA_URL}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
        log.info("requested Ollama unload of %s to free VRAM", OLLAMA_3B)
    except Exception as e:
        log.warning("could not ask Ollama to unload 3B (continuing): %r", e)

def _load_model():
    with _LOAD_LOCK:
        if _STATE["model"] is not None:
            return
        _STATE["loading"] = True
        try:
            _ollama_release_3b()
            time.sleep(1.0)
            from transformers import AutoModelForCausalLM, AutoTokenizer
            from peft import PeftModel
            t0 = time.time()
            tok = AutoTokenizer.from_pretrained(MODEL_DIR)
            # Pre-quantized NF4: quant config is read from the checkpoint; no fp16 spike.
            try:
                base = AutoModelForCausalLM.from_pretrained(MODEL_DIR, device_map={"": 0})
            except torch.cuda.OutOfMemoryError:
                log.warning("all-GPU load OOM; falling back to GPU+CPU offload via max_memory")
                torch.cuda.empty_cache()
                base = AutoModelForCausalLM.from_pretrained(
                    MODEL_DIR, device_map="auto",
                    max_memory={0: "3300MiB", "cpu": "8GiB"})
            model = PeftModel.from_pretrained(base, ADAPTER_DIR)
            model.eval()
            dev = next(model.parameters()).device
            torch.cuda.reset_peak_memory_stats()
            _STATE.update(model=model, tok=tok, device=str(dev), last_used=time.time())
            log.info("7B loaded in %.1fs | device=%s | VRAM=%d MiB",
                     time.time() - t0, dev, torch.cuda.memory_allocated() // 1024 // 1024)
        finally:
            _STATE["loading"] = False

def _unload_model():
    with _LOAD_LOCK:
        if _STATE["model"] is None:
            return
        _STATE["peak_vram_mib"] = torch.cuda.max_memory_allocated() // 1024 // 1024
        _STATE["model"] = None
        _STATE["tok"] = None
        import gc
        gc.collect()
        torch.cuda.empty_cache()
        log.info("7B unloaded (idle); VRAM released for the 3B")

def _idle_reaper():
    while True:
        time.sleep(15)
        if _STATE["model"] is None or _STATE["loading"]:
            continue
        # Never unload while a generation is running or an evaluation job holds a
        # lease — this is what keeps the 7B resident across a multi-call job and
        # prevents the supervisor relaunch that previously killed the server
        # between criteria.
        if _is_pinned():
            continue
        if (time.time() - _STATE["last_used"]) <= IDLE_UNLOAD_S:
            continue
        # Serialise against generation, then RE-CHECK under the lock: a long
        # generation may have just finished and refreshed last_used, or a new
        # request/lease may have started while we waited for the lock. Without
        # this re-check a 115s generation that outlasts the idle window would
        # trigger an unload the instant it completed, dropping the next call.
        should_exit = False
        with _LOCK:
            if (
                _STATE["model"] is not None
                and not _STATE["loading"]
                and not _is_pinned()
                and (time.time() - _STATE["last_used"]) > IDLE_UNLOAD_S
            ):
                _unload_model()
                should_exit = True
        if should_exit and os.environ.get("COURTLY_7B_EXIT_ON_IDLE", "1") == "1":
            # On a 4 GB GPU the bitsandbytes 4-bit weights are NOT reliably
            # returned to the driver by gc + empty_cache (Windows/WDDM keeps the
            # process's reserved VRAM), which would ghost-block the 3B hearing
            # model. Process exit is the only guaranteed release. The supervisor
            # (run_7b_supervised.*) relaunches a fresh process that holds ~0 VRAM
            # and lazy-loads on the next evaluation. This only fires when the
            # model is genuinely idle AND unpinned, so it never interrupts a job.
            log.info("7B idle and unpinned: exiting process to release GPU for the 3B (supervisor will relaunch)")
            sys.stdout.flush(); sys.stderr.flush()
            os._exit(0)

def _fn_for(schema):
    if schema is None:
        return None
    key = json.dumps(schema, sort_keys=True)
    if key not in _PARSER_CACHE:
        import transformers, transformers.tokenization_utils as _tu
        if not hasattr(_tu, "PreTrainedTokenizerBase"):
            _tu.PreTrainedTokenizerBase = transformers.PreTrainedTokenizerBase
        from lmformatenforcer import JsonSchemaParser
        from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
        _PARSER_CACHE[key] = build_transformers_prefix_allowed_tokens_fn(_STATE["tok"], JsonSchemaParser(schema))
    return _PARSER_CACHE[key]

# ---- API -------------------------------------------------------------------
app = FastAPI()

def _auth(req: Request):
    if req.headers.get("authorization", "") != f"Bearer {API_KEY}":
        raise HTTPException(status_code=401, detail="invalid api key")

@app.get("/health")
def health():
    with _ACTIVE_LOCK:
        active = _STATE["active_requests"]
        leases = len(_STATE["leases"])
    return {
        "status": "ok",
        "model_loaded": _STATE["model"] is not None,
        "loading": _STATE["loading"],
        "active_requests": active,
        "active_evaluation_jobs": leases,
        "pinned": active > 0 or leases > 0,
    }


@app.post("/lease/acquire")
async def lease_acquire(req: Request):
    """Pin the 7B resident for the duration of one evaluation job. The worker
    acquires a lease before the first criterion and releases it after the last,
    so the model is never unloaded (and the process never exits) between the
    job's sequential criterion calls. A TTL cap prevents a crashed worker from
    pinning forever."""
    _auth(req)
    lid = secrets.token_hex(8)
    with _ACTIVE_LOCK:
        _STATE["leases"][lid] = time.time() + LEASE_TTL_S
        _STATE["last_used"] = time.time()
        count = len(_STATE["leases"])
    log.info("evaluation lease %s acquired (active leases=%d); 7B pinned resident", lid, count)
    return {"lease_id": lid, "ttl_s": LEASE_TTL_S}


@app.post("/lease/renew")
async def lease_renew(req: Request):
    """Extend an active evaluation lease while a long job is still running."""
    _auth(req)
    try:
        body = await req.json()
    except Exception:
        body = {}
    lid = (body or {}).get("lease_id")
    now = time.time()
    with _ACTIVE_LOCK:
        expiry = _STATE["leases"].get(lid)
        renewed = expiry is not None and expiry >= now
        if renewed:
            _STATE["leases"][lid] = now + LEASE_TTL_S
            _STATE["last_used"] = now
        count = len(_STATE["leases"])
    if renewed:
        log.debug("evaluation lease %s renewed (active leases=%d)", lid, count)
    return {"renewed": renewed, "ttl_s": LEASE_TTL_S, "active_evaluation_jobs": count}


@app.post("/lease/release")
async def lease_release(req: Request):
    """Release a job's lease. Once no leases remain and no request is in flight,
    the idle reaper may unload the 7B after the idle window, restoring the GPU
    to the 3B for courtroom interactions."""
    _auth(req)
    try:
        body = await req.json()
    except Exception:
        body = {}
    lid = (body or {}).get("lease_id")
    with _ACTIVE_LOCK:
        existed = _STATE["leases"].pop(lid, None) is not None
        _STATE["last_used"] = time.time()
        count = len(_STATE["leases"])
    if existed:
        log.info("evaluation lease %s released (active leases=%d)", lid, count)
    return {"released": existed, "active_evaluation_jobs": count}

@app.get("/v1/models")
async def models(req: Request):
    _auth(req)
    return {"object": "list", "data": [{"id": MODEL_NAME, "object": "model", "owned_by": "courtly-local"}]}

@app.post("/v1/chat/completions")
async def chat(req: Request):
    _auth(req)
    body = await req.json()
    msgs = body.get("messages", [])
    max_tokens = int(body.get("max_tokens") or 256)
    temp = body.get("temperature", 0)
    schema = None
    rf = body.get("response_format") or {}
    if isinstance(rf, dict) and rf.get("type") == "json_schema":
        schema = (rf.get("json_schema") or {}).get("schema")

    with _in_flight(), _LOCK:
        if _STATE["model"] is None:
            _load_model()
        tok, model = _STATE["tok"], _STATE["model"]
        enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True)
        enc = {k: v.to(model.device) for k, v in enc.items()}
        in_len = enc["input_ids"].shape[1]
        gen = dict(max_new_tokens=max_tokens)
        if temp and float(temp) > 0:
            gen.update(do_sample=True, temperature=float(temp), top_p=float(body.get("top_p", 1.0)))
        else:
            gen.update(do_sample=False)
        constrained = False
        if schema is not None:
            # FAIL SAFE: never silently fall back to unconstrained generation.
            try:
                fn = _fn_for(schema)
            except Exception as e:
                raise HTTPException(status_code=503, detail="schema-constrained decoding unavailable: " + repr(e)[:160])
            if fn is None:
                raise HTTPException(status_code=503, detail="schema-constrained decoding unavailable")
            gen["prefix_allowed_tokens_fn"] = fn
            constrained = True
        # This GPU (e.g. 4 GB RTX 2050) is smaller than the NF4 7B footprint, so
        # generation peaks can hit CUDA OOM. An unhandled OOM poisons the CUDA
        # context and makes EVERY later request fail, which previously turned a
        # single transient OOM into a whole-report failure. Recover explicitly:
        # free all cached/garbage VRAM and retry once; only then fail closed.
        out = None
        last_oom = None
        for attempt in range(2):
            try:
                with torch.inference_mode():
                    out = model.generate(**enc, **gen)
                text = tok.decode(out[0][in_len:], skip_special_tokens=True)
                pt = int(in_len); ct = int(out.shape[1] - in_len)
                last_oom = None
                break
            except torch.cuda.OutOfMemoryError as e:  # type: ignore[attr-defined]
                last_oom = e
                try:
                    del out
                except Exception:
                    pass
                out = None
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.synchronize()
                log.warning("CUDA OOM on attempt %d (in_len=%d, max_new=%d); cleared cache and %s",
                            attempt + 1, in_len, max_tokens,
                            "retrying once" if attempt == 0 else "giving up")
        # Always release per-request VRAM so sequential criterion calls do not
        # accumulate (input tensors, generated ids, KV cache).
        try:
            del enc
        except Exception:
            pass
        try:
            del out
        except Exception:
            pass
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        if last_oom is not None:
            # Fail closed (never a silent unconstrained/degraded result). The
            # server stays alive and healthy for the remaining criteria; the
            # client's retry/recovery path re-queues this one criterion only.
            raise HTTPException(
                status_code=503,
                detail="evaluator GPU out of memory for this request (input too long for available VRAM); retry later",
            )
        _STATE["last_used"] = time.time()

    return {"id": "chatcmpl-" + secrets.token_hex(8), "object": "chat.completion",
            "created": int(time.time()), "model": MODEL_NAME,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct,
                      "constrained": constrained}}

if __name__ == "__main__":
    _verify_artifacts()
    threading.Thread(target=_idle_reaper, daemon=True).start()
    log.info("local 7B evaluator on http://%s:%d  (model id %s; lazy-load, idle-unload %.0fs)",
             HOST, PORT, MODEL_NAME, IDLE_UNLOAD_S)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
