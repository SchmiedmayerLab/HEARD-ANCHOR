<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# Running the pipelines

Use an authorized environment with a read-only BigQuery export and a separate writable dataset.
Queries replace tables in the work dataset. Use a dedicated dataset for each run. Restrict access
to the export, working tables, logs, model inputs and outputs, including QA samples, embeddings
and figures. Some steps print identifiers and free text. Keep them outside the checkout.

Set `TMPDIR` to a restricted directory for each run outside the checkout. Several analyses and
table scripts write DuckDB spill files there and otherwise default to `/tmp`.

## Source mapping

Map local tables or views to the [source schema](SOURCE_SCHEMA.md) before running ANCHOR.
Check the eligibility and consent restrictions on the export, the meaning of diagnosis dates,
measurement units, medication classes, code lists and missing-value conventions. Verify that
patient keys agree across all domains and review message direction, timestamp conventions and
thread linkage. Compare source and mapped counts in the authorized environment.

ANCHOR selects patients with portal activity. Its analytic cohort requires a medical advice
request and a codable index stage. HEARD reads that cohort, the annual stage table and clinical
intermediates for episode context. An episode spanning two years uses its start year.

## Environments

Use Python 3.11 on Linux x86_64. Create a separate virtual environment for each row. The
[execution order](PIPELINE.md) alternates SQL and Python steps. For example, install ANCHOR
from the repository root in a new environment.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r anchor/requirements-lock.txt
```

| Steps | Lock file |
| --- | --- |
| ANCHOR 12 and 22 | [ANCHOR](../anchor/requirements-lock.txt) |
| HEARD 10b, 12–18, 23 and 26 | [HEARD](../heard/requirements-lock.txt) |
| HEARD 11, 19–22, 24, 25 and 27, figure script 01 | [HEARD with vLLM](../heard/requirements-vllm-lock.txt) |
| Analysis, tables and the shard check | [Analysis](../analysis/requirements-lock.txt) |
| Figure scripts 02–08 | [Figures](../figures/requirements-lock.txt) |

Install Liberation Sans or Arimo for the figures. The extraction setup used one NVIDIA L40S with 46 GB per worker. Obtain model files under their
respective terms. Set `MODEL_PATH` to the local extraction snapshot. Provision the embedding
model in the authorized environment before processing records. The [model settings](../heard/requirements-vllm.txt)
and [embedding settings](../heard/requirements.txt) describe different PyTorch environments.

## Execution order

Install GNU gettext for `envsubst` and the Google Cloud CLI with `bq`. Configure access for the
CLI and Python Application Default Credentials using your institution's approved method. Copy
[the example](../config/pipeline.env.example) to `config/pipeline.env` and set the project,
source and work datasets and inclusive start and end years. Use trusted values only.

The following Bash example runs the first query. Review all five settings before executing it.

```bash
set -euo pipefail
set -a
source config/pipeline.env
set +a
: "${PROJECT_ID:?}" "${SOURCE_DATASET:?}" "${WORK_DATASET:?}" "${YEAR_START:?}" "${YEAR_END:?}"
test "$SOURCE_DATASET" != "$WORK_DATASET"
envsubst '$PROJECT_ID $SOURCE_DATASET $WORK_DATASET $YEAR_START $YEAR_END' \
  < anchor/01_cohort_base.sql | bq query --project_id="$PROJECT_ID" --nouse_legacy_sql
```

1. Continue through ANCHOR 02–23 in order, using the same substitution for each SQL file.
   Run `python anchor/12_prevent_compute.py` and `python anchor/22_prevent_by_year.py` at their
   numbered positions.
2. Run HEARD 01–10 in order. Export the corpus with 10b. Follow the arguments in the script
   headers and the [worker example](../heard/examples/run_shard.sbatch) for step 11.
   Follow the [model and shard checks](../studies/ckm/README.md) before extraction and merging.
3. Continue through HEARD 12–27. The CKM study ran steps 1–15 once per export of the record
   system and combined the two runs with [15b](../heard/15b_combine_exports.py) at a cut year
   of 2020. The [pipeline guide](PIPELINE.md) describes the clustering sweep and manual
   selection. Cluster IDs belong to a specific fit. Review and assign families
   for a new corpus before running analyses that use the study's labels.
4. Follow the [analyses](ANALYSIS.md), [tables](TABLES.md) and [figures](FIGURES.md) for the
   CKM study. The [manuscript index](MANUSCRIPT.md) maps figures, tables and sections to scripts
   and manual inputs.
