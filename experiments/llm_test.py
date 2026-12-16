import json, sys, time, urllib.request
from pathlib import Path
from pypdf import PdfReader

pdf = Path(sys.argv[1])
MODEL = sys.argv[2] if len(sys.argv) > 2 else "qwen3:4b-instruct"
schema = json.loads(Path("shared/schema/invoice.schema.json").read_text())
mode = "plumber" if "plumber" in sys.argv[3:] else ("layout" if "layout" in sys.argv[3:] else "plain")
if mode == "plumber":
    import pdfplumber
    with pdfplumber.open(pdf) as d:
        text = "\n".join(p.extract_text(layout=True, x_density=5) for p in d.pages)
else:
    text = "\n".join(p.extract_text(extraction_mode=mode) for p in PdfReader(pdf).pages)
import unicodedata
text = unicodedata.normalize("NFKC", text)
SYSTEM_PROMPT = Path("shared/prompts/extraction_system.txt").read_text()

body = {"model": MODEL, "stream": False, "format": schema,
        "options": {"temperature": 0, "num_ctx": 8192},
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": text}]}
if "nothink" in sys.argv[3:]:
    body["think"] = False
req = urllib.request.Request("http://localhost:11434/api/chat", data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"})
t0 = time.time()
resp = json.load(urllib.request.urlopen(req, timeout=600))
elapsed = time.time() - t0
out = json.loads(resp["message"]["content"])

def flat(x, p=""):
    if isinstance(x, dict):
        return {k2: v2 for k, v in x.items() for k2, v2 in flat(v, f"{p}{k}.").items()}
    if isinstance(x, list):
        return {k2: v2 for i, v in enumerate(x) for k2, v2 in flat(v, f"{p}{i}.").items()}
    return {p[:-1]: x}

gt = json.loads((Path("dataset/ground_truth") / pdf.parent.name / f"{pdf.stem}.json").read_text())
fo, fg = flat(out), flat(gt)
bad = [k for k in sorted(fo.keys() | fg.keys())
       if not (isinstance(fo.get(k), (int, float)) and isinstance(fg.get(k), (int, float))
               and abs(fo[k] - fg[k]) < 0.005) and fo.get(k) != fg.get(k)]

print(f"{pdf.name} | {MODEL} | {elapsed:.1f}s | tokeny in/out: {resp.get('prompt_eval_count')}/{resp.get('eval_count')}")
print(f"zgodne pola: {len(fg) - len(bad)}/{len(fg)}")
for k in bad:
    print(f"  {k}: model={fo.get(k)!r}  gt={fg.get(k)!r}")