#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""
Export of the stripped conversations to the parquet file the extraction reads.

The extraction runs outside BigQuery, on a machine with a GPU, and takes its corpus as a parquet
file. This writes that file from the table of 10_episode_conversations_stripped.sql, one page at
a time, so that neither the query result nor the matrix of transcripts is ever held in memory.
It can be run on a login node; the traffic is ordinary BigQuery REST pagination.

Only episodes with at least one patient message are exported, because an episode without one
carries no question by construction.

The quoted-history stripping has already happened in the table, so the pass over the turns here
finds nothing to remove; it produces the length statistics: the share of transcripts longer than
the extraction's character cut, and the share whose patient turns alone are longer.

Requires PROJECT_ID and WORK_DATASET in the environment, like the other steps that talk to
BigQuery.

Input:  ${WORK_DATASET}.episode_conversations_stripped
Output:
  --out  parquet with one row per episode, read by 11_run_extraction.py as its --corpus
"""
import argparse
import os
import re
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from google.cloud import bigquery

parser = argparse.ArgumentParser(
    description="Export of the stripped conversations to parquet.")
parser.add_argument("--out", required=True, help="output parquet file")
args = parser.parse_args()

PROJECT = os.environ["PROJECT_ID"]
DATASET = os.environ["WORK_DATASET"]
SRC = f"`{PROJECT}.{DATASET}.episode_conversations_stripped`"
OUT = args.out
PAGE_SIZE = 20000
CUT = 8000          # the character cut 11_run_extraction.py applies before tokenising

SEP    = "\n\n---\n\n"
MARKER = re.compile(r"-{2,}\s*Message\s*-{2,}", re.IGNORECASE)
COLS   = ["final_episode_id", "pat_map_id", "n_messages", "n_patient_msgs",
          "n_provider_msgs", "conv_start", "conv_end", "first_subject",
          "conversation_text", "both_direction"]


def strip_quoted(t):
    if not isinstance(t, str) or not t:
        return t
    out = []
    for turn in t.split(SEP):
        m = MARKER.search(turn)
        if m:
            turn = turn[:m.start()].rstrip()
        if turn.strip():
            out.append(turn)
    return SEP.join(out)


def patient_len(clean_text):
    # sum of chars in [PATIENT ...] turns only; turns look like
    # "[PATIENT | YYYY-MM-DD]\n<body>" or "[PROVIDER | ...]".
    if not isinstance(clean_text, str) or not clean_text:
        return 0
    tot = 0
    for turn in clean_text.split(SEP):
        if turn.lstrip().startswith("[PATIENT"):
            tot += len(turn)
    return tot


if __name__ == "__main__":
    client = bigquery.Client(project=PROJECT)
    job = client.query(f"""
        SELECT final_episode_id, pat_map_id, n_messages, n_patient_msgs, n_provider_msgs,
               conv_start, conv_end, first_subject, conversation_text
        FROM {SRC}
        WHERE n_patient_msgs > 0
    """)
    result = job.result(page_size=PAGE_SIZE)   # REST pagination (proxy-friendly)

    writer = None
    n = raw_sum = clean_sum = changed = emptied = both = 0
    over_cut = patient_over_cut = 0
    for page in result.pages:
        rows = [dict(r) for r in page]
        if not rows:
            continue
        df = pd.DataFrame(rows)
        raw = df["conversation_text"].str.len().fillna(0)
        df["conversation_text"] = df["conversation_text"].map(strip_quoted)
        cl = df["conversation_text"].str.len().fillna(0)
        n         += len(df)
        raw_sum   += int(raw.sum())
        clean_sum += int(cl.sum())
        changed   += int((cl != raw).sum())
        emptied   += int((df["conversation_text"].str.strip() == "").sum())
        df["both_direction"] = ((df["n_patient_msgs"] > 0) & (df["n_provider_msgs"] > 0)).astype(int)
        both += int(df["both_direction"].sum())
        over_cut         += int((cl > CUT).sum())
        pcl = df["conversation_text"].map(patient_len)
        patient_over_cut += int((pcl > CUT).sum())
        table = pa.Table.from_pandas(df[COLS], preserve_index=False)
        if writer is None:
            writer = pq.ParquetWriter(OUT, table.schema)
        writer.write_table(table)
        if n % 200000 < PAGE_SIZE:
            print(f"  ...{n} episodes processed", flush=True)
    if writer is not None:
        writer.close()

    print(f"\nread {n} patient-bearing episodes")
    print(f"changed {100*changed/n:.1f}% | length reduction {100*(1-clean_sum/raw_sum):.1f}% | "
          f"emptied {emptied}")
    print(f"mean chars {clean_sum/n:.0f} | both_direction {both}")
    print(f"\n--- TRANSCRIPT LENGTH AGAINST THE {CUT}-CHARACTER CUT ---")
    print(f"transcript longer than the cut : {over_cut} ({100*over_cut/n:.2f}%)")
    print(f"patient turns alone longer     : {patient_over_cut} ({100*patient_over_cut/n:.3f}%)"
          f"   <- only these can lose a question")
    print(f"\nwrote {OUT}")
