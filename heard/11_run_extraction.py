#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Extraction: read the episode transcripts and extract the patient questions.

One worker of a sharded, resumable run. The corpus parquet is partitioned by
its row groups; worker K processes the row groups whose index modulo the
number of workers equals K, so any number of workers can run in parallel
without coordinating. Each shard is written atomically and skipped if it
already exists, so an interrupted run resumes and the number of workers may
change between runs.

For every episode the model returns JSON, which is parsed in three layers:
the whole object if it is valid, otherwise each extraction object on its own,
otherwise the episode is marked as failed. The raw model output is kept for
every episode so that the parse can be repeated later without rerunning the
model.

Reads   the parquet given by --corpus
Writes  one parquet per shard into --out-dir

Requires MODEL_PATH in the environment, pointing at the local model, and the
extraction prompt module next to this file. See examples/run_shard.sbatch for
a cluster launcher.

    python 11_run_extraction.py --node-id 0 --num-nodes 8 \
        --corpus conversations.parquet --out-dir shards/
"""

import os, json, re, sys, argparse
os.environ["VLLM_LOGGING_LEVEL"] = "WARNING"
os.environ["VLLM_USE_FLASHINFER_SAMPLER"] = "0"
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--node-id",    type=int, required=True, help="0-based node index")
ap.add_argument("--num-nodes",  type=int, required=True, help="total nodes running")
ap.add_argument("--max-tokens", type=int, default=2500)
ap.add_argument("--corpus",     required=True, help="parquet file of the stripped conversations")
ap.add_argument("--out-dir",    required=True, help="directory that receives one parquet per shard")
args = ap.parse_args()

DATA   = args.corpus
OUTDIR = args.out_dir
os.makedirs(OUTDIR, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extraction_prompt as prompt

# ---------- layered parser: clean JSON, then per-object salvage, then fail ----------
_REQUIRED = {"canonical_question", "question_type", "provider_answer", "answer_status"}
def _objects(text):
    depth, start = 0, None
    for i, c in enumerate(text):
        if c == "{":
            if depth == 0: start = i
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0 and start is not None:
                yield text[start:i+1]; start = None
def _f_str(obj, key):
    m = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"' % key, obj, re.DOTALL)
    if not m: return None
    try: return json.loads('"%s"' % m.group(1), strict=False)
    except Exception: return m.group(1)
def _f_answer(obj):
    m = re.search(r'"provider_answer"\s*:\s*(null|"(?:[^"\\]|\\.)*")', obj, re.DOTALL)
    if not m: return None
    if m.group(1) == "null": return None
    try: return json.loads(m.group(1), strict=False)
    except Exception: return m.group(1)[1:-1]
def _f_qtype(obj):
    m = re.search(r'"question_type"\s*:\s*(\{[^}]*\})', obj, re.DOTALL)
    if not m: return {}
    try: return json.loads(m.group(1), strict=False)
    except Exception: return {}
def _f_specifics(obj):
    out = []
    for m in re.finditer(r'"mentioned_specifics"\s*:\s*(\[[^\]]*\])', obj, re.DOTALL):
        try:
            arr = json.loads(m.group(1), strict=False)
            if isinstance(arr, list): out = arr
        except Exception: continue
    return out
def _salvage(obj):
    cq = _f_str(obj, "canonical_question"); st = _f_str(obj, "answer_status")
    if cq is None or st is None: return None
    return {"canonical_question": cq, "mentioned_specifics": _f_specifics(obj),
            "question_type": _f_qtype(obj), "provider_answer": _f_answer(obj), "answer_status": st}
def parse_extractions(text):
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t); t = re.sub(r"\n?```\s*$", "", t).strip()
    cands = [b for b in _objects(t) if '"extractions"' in b]
    if cands:
        try:
            obj = json.loads(cands[-1], strict=False)
            if isinstance(obj.get("extractions"), list):
                return obj["extractions"], True, "clean"
        except Exception: pass
    arr_start = t.find('"extractions"'); region = t[arr_start:] if arr_start != -1 else t
    salvaged, any_broken = [], False
    for ob in _objects(region):
        if '"canonical_question"' not in ob: continue
        try:
            o = json.loads(ob, strict=False)
            if isinstance(o, dict) and _REQUIRED.issubset(o.keys()):
                salvaged.append(o); continue
        except Exception: pass
        s = _salvage(ob)
        if s: salvaged.append(s); any_broken = True
    if salvaged: return salvaged, True, ("repaired" if any_broken else "clean")
    return [], False, "failed"

# ---------- deterministic shard assignment: one parquet row group is one shard ----------
# Worker K processes the row groups whose index modulo num_nodes equals K and reads each row
# group on its own rather than loading the whole corpus, which keeps memory per worker at the
# size of one row group. No global sort is needed: every episode is processed exactly once
# regardless of order, and the row group index is a deterministic, disjoint partition key.
import pyarrow.parquet as pq
_PQ_COLS = ["final_episode_id", "pat_map_id", "conversation_text", "both_direction"]
pqfile = pq.ParquetFile(DATA)
n_shards = pqfile.metadata.num_row_groups          # from the file footer; one row group is one shard
my_shards = [i for i in range(n_shards) if i % args.num_nodes == args.node_id]
print(f"node {args.node_id}/{args.num_nodes}: {pqfile.metadata.num_rows} episodes | "
      f"{n_shards} row-group shards total | {len(my_shards)} assigned to me", flush=True)

# ---------- model loaded once per worker ----------
from vllm import LLM, SamplingParams
llm = LLM(model=os.environ["MODEL_PATH"], quantization="compressed-tensors",
          kv_cache_dtype="fp8",
          max_model_len=6144, gpu_memory_utilization=0.92, enforce_eager=True)
          # An eight-bit key-value cache and a context of 6144 tokens were the fastest
          # combination on the hardware used; a larger context loaded but ran an order of
          # magnitude slower. The few episodes that exceed the budget are trimmed by
          # fit_conv rather than accommodated by a larger context. Prefix caching is off.
sp = SamplingParams(temperature=0.0, max_tokens=args.max_tokens)

# ---------- token-aware prompt fit ----------
# The token count is taken by rendering the conversation to a string and encoding it, because
# the tokenising path of the chat template returns a dictionary length in this environment and
# would silently disable the guard. The sanity assertion below aborts loudly if the
# measurement ever breaks again.
tok = llm.get_tokenizer()
# The engine cap is MAX_LEN; OUTPUT_ROOM tokens are reserved for the JSON output, so the
# input prompt must stay within INPUT_BUDGET. What remains for the transcript is the budget
# minus the prompt overhead, which is printed below. Every episode is measured; a short cut
# based on character length is deliberately absent, because the overhead of the prompt makes
# character length a poor predictor of the token count.
MAX_LEN     = 6144
OUTPUT_ROOM = 1144
INPUT_BUDGET = MAX_LEN - OUTPUT_ROOM          # = 5000 input tokens allowed (leaves output room)
_BASE = [{"role": "system", "content": prompt.SYSTEM_PROMPT}] + prompt.FEWSHOT_MESSAGES
def _make_conv(t):
    return _BASE + [{"role": "user", "content": prompt.build_user_prompt(t)}]
def _ntok(c):
    s_ = tok.apply_chat_template(c, add_generation_prompt=True, tokenize=False)
    n = len(tok(s_, add_special_tokens=False).input_ids)
    assert n > 3000, f"_ntok sanity fail: {n} - measurement broken, abort rather than silent no-guard"
    return n
def fit_conv(text):
    text = str(text)[:8000]
    c = _make_conv(text)
    if _ntok(c) <= INPUT_BUDGET:
        return c, text
    ids = tok.encode(text)                      # dense episode: binary-search the largest prefix
    lo, hi = 0, len(ids)
    while lo < hi:
        m = (lo + hi + 1) // 2
        if _ntok(_make_conv(tok.decode(ids[:m]))) <= INPUT_BUDGET:
            lo = m
        else:
            hi = m - 1
    text = tok.decode(ids[:lo]); c = _make_conv(text)
    while _ntok(c) > INPUT_BUDGET and lo > 10:  # guarantee the budget is met
        lo = int(lo * 0.8); text = tok.decode(ids[:lo]); c = _make_conv(text)
    return c, text
_ovh = _ntok(_make_conv(""))
print(f"[fit] overhead={_ovh} | MAX_LEN={MAX_LEN} | INPUT_BUDGET={INPUT_BUDGET} | transcript~{INPUT_BUDGET-_ovh}", flush=True)

# ---------- process assigned shards (skip completed = resume) ----------
for si in my_shards:
    out_path = f"{OUTDIR}/shard_{si:04d}.parquet"
    if os.path.exists(out_path):
        print(f"  shard {si:04d}: exists -> skip (resume)", flush=True)
        continue
    chunk = pqfile.read_row_group(si, columns=_PQ_COLS).to_pandas()
    fitted = [fit_conv(t) for t in chunk["conversation_text"]]
    conv   = [c for c, _ in fitted]
    outs = llm.chat(conv, sp)
    rows = []
    for j, o in enumerate(outs):
        raw = o.outputs[0].text
        try:
            ext, ok, mode = parse_extractions(raw)
        except Exception:
            ext, ok, mode = [], False, "failed"
        rows.append({
            "final_episode_id": str(chunk.iloc[j]["final_episode_id"]),
            "pat_map_id":       str(chunk.iloc[j]["pat_map_id"]),
            "both_direction":   int(chunk.iloc[j]["both_direction"]),
            "n_questions":      len(ext),
            "parse_ok":         ok,
            "parse_mode":       mode,
            "extractions":      json.dumps(ext),
            "raw_output":       raw,          # kept for every episode so it can be reparsed later
        })
    tmp = out_path + ".tmp"
    pd.DataFrame(rows).to_parquet(tmp)
    os.replace(tmp, out_path)                  # atomic write, so a kill leaves no partial shard
    okc = sum(r["parse_ok"] for r in rows)
    rep = sum(r["parse_mode"] == "repaired" for r in rows)
    fail = sum(not r["parse_ok"] for r in rows)
    print(f"  shard {si:04d}: {len(rows)} eps | parse_ok {okc}/{len(rows)} "
          f"(repaired {rep}, failed {fail}) -> {out_path}", flush=True)

done = sum(os.path.exists(f"{OUTDIR}/shard_{s:04d}.parquet") for s in my_shards)
print(f"node {args.node_id} DONE: {done}/{len(my_shards)} of my shards complete", flush=True)
