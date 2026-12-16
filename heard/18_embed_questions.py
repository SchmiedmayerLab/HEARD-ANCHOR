#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Sentence embeddings of the unique normalized questions.

Encodes every row of the list written by 16_unique_questions.py with
sentence-transformers/all-MiniLM-L6-v2: 384 dimensions, L2-normalized, float32, encoder batch
size 1024. Row i of the output is the embedding of row i of the input.

The output is a .npy file written through a memory map in chunks, so the matrix is never held
in memory; opening it truncates an existing file of the same name. Every chunk is checked for
null or empty texts before encoding. At the end every row of the written matrix is checked for
NaN, a norm of zero and a norm that deviates from 1 by more than 1e-3; any such row stops the
script.

The model runs on a GPU when one is available and on the CPU otherwise, without saying which;
on a CPU the run is many times slower.

Inputs:
  --unique  the list written by 16_unique_questions.py (its --out)
Output:
  --out     .npy matrix, one row per unique question, 384 columns, float32
"""
import argparse
import time
import numpy as np
import pyarrow.parquet as pq
from sentence_transformers import SentenceTransformer

parser = argparse.ArgumentParser(
    description="Sentence embeddings of the unique normalized questions.")
parser.add_argument("--unique", required=True,
                    help="unique question list written by 16_unique_questions.py")
parser.add_argument("--out", required=True, help="output .npy matrix")
args = parser.parse_args()

UNIQ = args.unique
OUT = args.out
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"
DIM = 384
CHUNK = 500_000          # texts pulled into RAM at a time
ENC_BATCH = 1024         # fixed encoder batch size

print("=" * 78)
print("embed the unique normalized questions")
print("=" * 78)
t0 = time.time()

n = pq.ParquetFile(UNIQ).metadata.num_rows
print(f"unique questions to embed : {n:,}")
print(f"output                    : {OUT}")
print(f"output size               : {n*DIM*4/1e9:.1f} GB (float32 memmap)")

model = SentenceTransformer(MODEL, revision=REVISION)
print(f"model loaded: {MODEL} at {REVISION[:8]} ({time.time()-t0:.0f}s)")

emb = np.lib.format.open_memmap(OUT, mode="w+", dtype=np.float32, shape=(n, DIM))

pf = pq.ParquetFile(UNIQ)
pos = 0
for b in pf.iter_batches(columns=["q_norm"], batch_size=CHUNK):
    texts = b.column(0).to_pylist()
    # The encoder fails deep inside a run on a null text, so every chunk is checked first.
    bad = [i for i, t in enumerate(texts) if not isinstance(t, str) or t == ""]
    assert not bad, f"{len(bad)} null/empty texts at rows {pos+bad[0]}..; rebuild the unique list"
    v = model.encode(texts, batch_size=ENC_BATCH, convert_to_numpy=True,
                     normalize_embeddings=True, show_progress_bar=False)
    emb[pos:pos + len(texts)] = v.astype(np.float32, copy=False)
    pos += len(texts)
    el = time.time() - t0
    eta = el / pos * (n - pos)
    print(f"  embedded {pos:,}/{n:,} ({100*pos/n:.1f}%) | {el:.0f}s elapsed, ~{eta:.0f}s left",
          flush=True)

emb.flush()
print(f"\nembedding done: {pos:,} vectors [{time.time()-t0:.0f}s]")

# ---- validation: every row finite, non-zero and of unit norm ---------------------------
X = np.load(OUT, mmap_mode="r")
N, D = X.shape
nan = zero = off = 0
step = 500_000
for i in range(0, N, step):
    blk = np.asarray(X[i:i + step], dtype=np.float32)
    nan += int(np.isnan(blk).any(axis=1).sum())
    nrm = np.linalg.norm(blk, axis=1)
    zero += int((nrm == 0).sum())
    off += int((np.abs(nrm - 1.0) > 1e-3).sum())
print(f"full-matrix check over {N:,} x {D}: NaN rows {nan}, zero-norm {zero}, "
      f"off-norm (|L2-1| > 1e-3) {off}   [{time.time()-t0:.0f}s]", flush=True)
assert nan == zero == off == 0, "embeddings contain NaN, zero or non-normalized rows!"
print("L2 normalization verified")

print(f"\n--- RESULT ---")
print(f"  vectors      : {pos:,} x {DIM}")
print(f"  file         : {OUT}")
print(f"  wall time    : {time.time()-t0:.0f}s")
print("=" * 78)
