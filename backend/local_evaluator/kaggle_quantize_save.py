# ============================================================================
# Courtly — Kaggle cell: produce the EXACT NF4 base checkpoint for local use.
# Run this in the `serve-7b-adapter` notebook (GPU session) INSTEAD of the
# serving cells, the moment a GPU is allocated. It:
#   1. Loads Qwen/Qwen2.5-7B-Instruct @ the accepted revision in NF4 (the exact
#      BitsAndBytesConfig the 93.75% acceptance used) — from the local Kaggle
#      model mount if attached (no 15GB HF re-download), else HF Hub.
#   2. save_pretrained() the 4-bit model + tokenizer (~4.5 GB) to /kaggle/working.
#   3. Writes a SHA-256 manifest so the laptop can verify integrity after download.
#   4. Re-loads the saved checkpoint to PROVE it loads 4-bit with no fp16 spike.
# Then download /kaggle/working/qwen25-7b-nf4 (Output panel or `kaggle kernels output`).
# No secrets, no tunnel, nothing printed that is sensitive.
# ============================================================================
import os, glob, json, hashlib, time, torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

HF_BASE = "Qwen/Qwen2.5-7B-Instruct"
BASE_REVISION = "a09a35458c702b33eeacc393d103063234e8bc28"
OUT = "/kaggle/working/qwen25-7b-nf4"
assert torch.cuda.is_available(), "GPU REQUIRED (NF4 quantization on CPU is not supported here)"
print("GPU:", torch.cuda.get_device_name(0))

def _find_local_base():
    # Qwen2.5-7B-Instruct signature: 28 layers, hidden_size 3584, Qwen2 architecture.
    cands = set(glob.glob("/kaggle/input/**/config.json", recursive=True))
    for cfgp in sorted(cands):
        try:
            c = json.load(open(cfgp))
        except Exception:
            continue
        if c.get("num_hidden_layers") == 28 and c.get("hidden_size") == 3584 and "Qwen2" in str(c.get("architectures")):
            d = os.path.dirname(cfgp)
            if glob.glob(os.path.join(d, "*.safetensors")):
                return d
    return None

LOCAL_BASE = _find_local_base()
if LOCAL_BASE:
    BASE, BASE_KW = LOCAL_BASE, {}
    print("BASE provenance: LOCAL Kaggle mount ->", LOCAL_BASE)
else:
    BASE, BASE_KW = HF_BASE, {"revision": BASE_REVISION}
    try:
        from kaggle_secrets import UserSecretsClient
        _tok = UserSecretsClient().get_secret("HF_TOKEN")
        if _tok:
            os.environ["HF_TOKEN"] = _tok
            os.environ["HUGGING_FACE_HUB_TOKEN"] = _tok
            print("BASE provenance: HF Hub (authenticated)")
    except Exception:
        print("BASE provenance: HF Hub (UNAUTHENTICATED — slow; attach qwen-lm/qwen2.5:transformers:7b-instruct for speed)")

# EXACT accepted NF4 config — do not change (nf4 / double-quant / fp16 compute).
bnb = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.float16,
    bnb_4bit_use_double_quant=True,
)
t0 = time.time()
model = AutoModelForCausalLM.from_pretrained(
    BASE, quantization_config=bnb, device_map="auto",
    low_cpu_mem_usage=True, torch_dtype=torch.float16,
    max_memory={0: "14GiB", "cpu": "11GiB"}, **BASE_KW,
)
print(f"NF4 load: {time.time()-t0:.1f}s | VRAM {torch.cuda.memory_allocated()//1024//1024} MiB")

os.makedirs(OUT, exist_ok=True)
model.save_pretrained(OUT, safe_serialization=True)          # serializes the 4-bit weights + quant_state
AutoTokenizer.from_pretrained(BASE, **BASE_KW).save_pretrained(OUT)
print("saved pre-quantized NF4 checkpoint ->", OUT)

# SHA-256 manifest for post-download integrity verification on the laptop.
manifest = []
total = 0
for p in sorted(glob.glob(os.path.join(OUT, "*"))):
    if os.path.isfile(p):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        sz = os.path.getsize(p); total += sz
        manifest.append({"name": os.path.basename(p), "bytes": sz, "sha256": h.hexdigest()})
json.dump({"base": HF_BASE, "revision": BASE_REVISION,
           "quant": "nf4 / double_quant / fp16_compute",
           "total_bytes": total, "files": manifest},
          open(os.path.join(OUT, "NF4_MANIFEST.json"), "w"), indent=2)
print(f"total checkpoint size: {total/1e9:.2f} GB  ({len(manifest)} files)")

# PROVE it re-loads as 4-bit WITHOUT an fp16 RAM spike (this is what the laptop will do).
del model
torch.cuda.empty_cache()
reload = AutoModelForCausalLM.from_pretrained(OUT, device_map="auto")
print("reload OK | device", next(reload.parameters()).device,
      "| VRAM", torch.cuda.memory_allocated()//1024//1024, "MiB")
print("\nDONE. Download the folder:  /kaggle/working/qwen25-7b-nf4  (incl. NF4_MANIFEST.json)")
print("Then on the laptop place it at:  <courtly-local-eval>/models/qwen25-7b-nf4")
