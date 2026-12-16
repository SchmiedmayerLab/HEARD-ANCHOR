<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# Pipeline

## ANCHOR

ANCHOR applies one guideline stage definition uniformly to every patient. On the patient level the
definition is evaluated once, at the patient's index date; on the year level it is evaluated once
per calendar year at a fixed annual anchor, which turns stage into a time series that can be
attached to any dated event in the record.

The layers are:

1. **Cohort spine.** One row per eligible patient, carrying the demographic attributes that later
   steps join to. Eligibility is a cohort decision (adult, living, valid record, at least one portal
   message) and is independent of the staging definition.
2. **Source layer.** One table per data domain: diagnoses, laboratory results, medications and
   vitals. Each table defines which raw records count, through code sets, LOINC allowlists and
   medication class matching; the diagnosis, laboratory and medication tables label every row with
   the finding, analyte or medication class it represents. Some later steps read further export
   tables directly (radiology reports, tobacco documentation, ankle-brachial index measurements,
   messaging); every export table and column the pipeline relies on is listed in
   [SOURCE_SCHEMA.md](SOURCE_SCHEMA.md).
3. **Anchor layer.** One anchor date per patient.
4. **Criteria layer.** The measured criteria at the index date: diagnosis flags counted
   cumulatively up to the anchor, and, within a 24-month lookback that ends at the anchor, the most
   recent BMI, office-visit encounters with elevated blood pressure, the most recent laboratory
   values after plausibility bounds, the minimum eGFR and maximum UACR, and active medication
   classes. From these it derives the Stage 1 criteria and the hypertension, type 2 diabetes and
   metabolic syndrome criteria. No stage is assigned here.
5. **Staging inputs.** Per-patient inputs beyond the four source domains: resolved sex, smoking
   status, cardiac biomarkers, the inputs and result of the cardiovascular risk equations,
   subclinical atherosclerosis (coronary artery calcium and the ankle-brachial index), and atrial
   fibrillation and kidney failure flags. Each is built by its own file and summarises the whole
   record or its most recent values.
6. **Staging layer.** Joins the criteria and the staging inputs, derives the remaining criteria
   (triglycerides, the KDIGO risk grid, kidney failure, clinical cardiovascular disease) and assigns
   exactly one stage per patient.
7. **Year layer.** The evaluation repeated for each patient of the analytic frame and each
   calendar year in the configured range, at an anchor of 31 December, 23:59:59. Measured values use
   the 24-month lookback before the anchor, diagnoses count cumulatively up to the anchor by their
   start date, and the annual staging inputs (coronary calcium, ankle-brachial index, cardiac
   biomarkers, predicted risk) are computed per year. The year
   criteria file holds the criteria and the derived criteria, the year staging file joins the annual
   inputs and assigns the stage.

### Category vocabulary

A label in the source layer names a clinical finding, never a stage. The mapping from findings to
stages belongs to the staging layer.

| Prefix | Meaning |
|---|---|
| `CVD_` | clinical cardiovascular disease |
| `CKD_` | chronic kidney disease, by severity |
| `RISK_` | cardiometabolic risk factor |
| `INFO_` | not a staging criterion; `INFO_t1d` is read as a diabetes indicator by the risk equation inputs |

### Files

Run the files in numbered order.

| File | Builds |
|---|---|
| `anchor/01_cohort_base.sql` | `cohort_base`, the cohort spine |
| `anchor/02_cohort_dx_long.sql` | `cohort_dx_long`, labelled diagnoses |
| `anchor/03_cohort_lab_panel.sql` | `cohort_lab_panel`, labelled laboratory results |
| `anchor/04_cohort_med_long.sql` | `cohort_med_long`, labelled medication orders |
| `anchor/05_cohort_vitals_long.sql` | `cohort_vitals_long`, encounter vitals |
| `anchor/06_cohort_index_dates.sql` | `cohort_index_dates`, one anchor date per patient |
| `anchor/07_cohort_ckm_criteria.sql` | `cohort_ckm_criteria`, all criteria at the anchor |
| `anchor/08_cohort_sex.sql` | `cohort_sex`, resolved sex per patient |
| `anchor/09_cohort_smoking.sql` | `cohort_smoking`, current cigarette smoking per patient |
| `anchor/10_cohort_prehf_biomarker.sql` | `cohort_prehf_biomarker`, ambulatory cardiac biomarker positivity |
| `anchor/11_cohort_prevent_input.sql` | `cohort_prevent_input`, inputs for the risk equations |
| `anchor/12_prevent_compute.py` | `cohort_prevent_result`, predicted risk per patient |
| `anchor/13_cohort_cac_reports.sql` | `cohort_cac_reports`, coronary calcium reports with the extracted Agatston score |
| `anchor/14_cohort_cac_abi.sql` | `cohort_cac` and `cohort_abi`, coronary calcium and ankle-brachial index per patient |
| `anchor/15_cohort_dx_lifetime.sql` | `cohort_dx_lifetime`, atrial fibrillation and kidney failure over the whole record |
| `anchor/16_cohort_ckm_staged.sql` | `cohort_ckm_staged`, one stage per patient |
| `anchor/17_cohort_analytic.sql` | `cohort_analytic`, the analytic frame of staged portal patients |
| `anchor/18_cohort_ckm_year_criteria.sql` | `cohort_ckm_year_criteria`, the criteria per patient and year |
| `anchor/19_cohort_cac_abi_by_year.sql` | `cohort_cac_by_year` and `cohort_abi_by_year`, coronary calcium and ankle-brachial index per patient and year |
| `anchor/20_cohort_prehf_by_year.sql` | `cohort_prehf_by_year`, cardiac biomarker positivity per patient and year |
| `anchor/21_cohort_prevent_input_by_year.sql` | `cohort_prevent_input_by_year`, inputs for the risk equations per patient and year |
| `anchor/22_prevent_by_year.py` | `cohort_prevent_result_by_year`, predicted risk per patient and year |
| `anchor/23_cohort_ckm_staged_by_year.sql` | `cohort_ckm_staged_by_year`, one stage per patient and year |

### Outputs

`cohort_ckm_staged` holds one stage per patient at the index date, `cohort_ckm_staged_by_year` one
stage per patient and calendar year. Both keep the criteria and input flags they were built from
next to the stage, so an analysis can trace a stage back to the findings that produced it.

## HEARD

HEARD works on the patient medical advice requests of the analytic frame. Its layers are:

1. **Messages.** One row per message, with the line fragments of the export joined back into one
   text, empty messages dropped and exact duplicates reduced to one row.
2. **Episodes.** Messages are grouped into threads by the reply chain of the export, and threads
   into conversation episodes by their timing and subject lines, so that one episode holds one
   exchange between a patient and the care team.
3. **Staged episodes.** Each episode receives the stage of its patient in the calendar year of the
   episode, from the ANCHOR year layer.
4. **Extraction corpus.** The message text is converted from rich text to plain text and freed of
   embedded image data, assembled into one transcript per episode, and freed of quoted message
   history, which yields the input of the language model extraction.
5. **Extraction.** A locally hosted language model reads one transcript at a time and returns, per
   patient question, the question as a standalone question, the specifics the patient stated, a
   question type, the provider's reply and whether the question was answered, deferred or left
   unanswered. The prompt asks the model to remove identifiers. Extracted text remains sensitive.
6. **Extraction checks.** The shards are merged into one table per episode and one per question,
   and screened for quality. Every extracted reply is compared with the answers of the worked
   examples in the prompt; each match is checked against its own transcript, and the episodes with
   a confirmed leak are excluded from all later question steps.
7. **Question set.** Questions without text are left out of the clustering. The others are
   normalized (trimmed, lower-cased, whitespace collapsed), each distinct text is kept once, and
   every question keeps its normalized text as the key that carries results back to it. Each
   distinct text is embedded with a sentence transformer, and every row of the matrix is checked.
8. **Clustering.** The embeddings are reduced to ten dimensions with UMAP from a precomputed
   neighbour graph and clustered with HDBSCAN. The final clustering reproduces the sweep labels of
   the chosen `min_cluster_size` and gives every question the label of its text: a cluster, noise
   (`-1`), or `-2` for a text that is not in the unique list. Stability is measured by repeating the
   whole chain with other seeds and separating the stability of the themes from movement of the
   noise boundary.
9. **Families.** For every cluster, the category mix of the extracted question types, a keyword
   signature and sample texts are laid out side by side. Names and families are assigned by hand
   from that evidence and recorded in a family file.

### Choosing `min_cluster_size`

The value depends on the corpus and has no default. It is chosen in three steps. First,
`21_cluster_sweep.py` runs once per value on a grid set as shares of the number of unique
questions; the grid used here spanned about 0.06 to 0.5 percent in six steps. Second,
`22_sweep_summary.py` collates the runs: a plateau in cluster count and noise share marks a stable
regime, and a step at which noise falls sharply while the largest cluster more than doubles marks
distinct themes being merged. Third, `23_cluster_inspection.py` prints seeded samples from the
largest clusters for the shortlisted values, and the value is chosen on that reading.
`16_unique_questions.py` prints a starting point for the grid, about 0.25 percent of the unique
texts, so the sweep can be set up before the layout exists. The finer setting is preferred where a
large cluster at the coarser one hides themes that separate and where mixed clusters resolve, as
long as it does not split clusters that read as one theme. The choice is a documented judgement,
not a formula.

### Family file

The family assignment is a CSV with exactly one row per cluster of
`24_final_clustering.py`; noise is not listed. The columns are `cluster`, the cluster number;
`name`; `family`; and `n_questions`, the number of questions in the cluster, taken from the table of
`27_cluster_evidence.py`. Two further columns are optional and not read: `family_alt`, the
second-choice family, and `decision_basis`, the signal that decided the assignment and why.
`heard/examples/cluster_families.csv` shows the format.

### Files

Run the numbered files in order, after ANCHOR. Files without a number are imported by the numbered
ones rather than run on their own.

| File | Builds |
|---|---|
| `heard/01_messages.sql` | `messages`, one row per patient medical advice request |
| `heard/02_threads.sql` | `threads`, messages grouped by reply chain |
| `heard/03_episode_thread_map.sql` | `episode_thread_map`, provisional episode per thread by timing |
| `heard/04_episode_transition_test.sql` | `episode_transition_test`, subject-line test of each thread transition, and the transitions per class |
| `heard/05_episodes.sql` | `episodes`, final episode per thread |
| `heard/06_episodes_staged.sql` | `episodes_staged`, one row per episode with the stage of its year |
| `heard/07_episodes_ehr_context.sql` | `episodes_ehr_context`, the criteria at the start of each included episode; no later step reads it, it is the clinical context an analysis joins onto the questions |
| `heard/08_messages_clean.sql` | `messages_clean`, message text converted from rich text to plain text |
| `heard/09_episode_conversations.sql` | `episode_conversations`, one transcript per included episode |
| `heard/10_episode_conversations_stripped.sql` | `episode_conversations_stripped`, transcripts without quoted history |
| `heard/10b_export_corpus.py` | the stripped conversations as a parquet file, the corpus the extraction reads |
| `heard/11_run_extraction.py` | one worker of the sharded extraction run |
| `heard/12_merge_extractions.py` | one table per episode and one per question; the later steps read the question table, the episode table carries the extraction metadata for an analysis |
| `heard/13_extraction_qa.py` | quality screens over the extraction shards |
| `heard/14_leak_census.py` | few-shot prompt text in extracted answers, each match checked against its own transcript |
| `heard/15_leak_exclusion_list.py` | the episodes with a confirmed leak, as a list the question steps exclude |
| `heard/15b_combine_exports.py` | combines the question tables, exclusion lists and episode exports of two runs on two exports into one corpus, with a cut year and unique episode numbers |
| `heard/16_unique_questions.py` | each distinct normalized question text once, in the row order of the embeddings |
| `heard/17_question_table.py` | every question with its normalized join key, without the leak-excluded episodes |
| `heard/18_embed_questions.py` | one sentence embedding per unique question, in the same row order |
| `heard/19_knn_graph.py` | the 30 nearest neighbours of every question embedding, for the layout |
| `heard/20_umap_layout.py` | a 10-dimensional UMAP layout of the question embeddings |
| `heard/21_cluster_sweep.py` | HDBSCAN on the layout for one value of `min_cluster_size`, one run of the sweep |
| `heard/22_sweep_summary.py` | the sweep collated into one table, with merge patterns marked; needs only the Python standard library |
| `heard/23_cluster_inspection.py` | question-level noise and seeded samples of the largest clusters, for choosing `min_cluster_size` |
| `heard/24_final_clustering.py` | the clustering at the chosen `min_cluster_size`, with the cluster of every question |
| `heard/25_seed_stability.py` | the whole clustering repeated for one seed and compared with the reference partition |
| `heard/26_stability_decomposition.py` | the seed runs split into theme stability and noise-boundary movement |
| `heard/27_cluster_evidence.py` | category mix, keyword signature and sample texts per cluster, the evidence for naming and family assignment |
| `heard/extraction_prompt.py` | the extraction prompt, imported by the extraction runner |
| `heard/examples/run_shard.sbatch` | example cluster launcher, not part of the pipeline |
| `heard/examples/cluster_families.csv` | the format of the manual family assignment, with one invented row |

## Configuration

Every file refers to BigQuery through five placeholders: `${PROJECT_ID}`, `${SOURCE_DATASET}` and
`${WORK_DATASET}`, and, for the year layer, `${YEAR_START}` and `${YEAR_END}`. Copy
`config/pipeline.env.example` to `config/pipeline.env`, fill in the values, and substitute them at
run time:

```bash
set -a; source config/pipeline.env; set +a
envsubst < anchor/01_cohort_base.sql | bq query --nouse_legacy_sql
```

The extraction step runs outside BigQuery, on a machine with a GPU, and reads the corpus as the
parquet file that `heard/10b_export_corpus.py` writes from `episode_conversations_stripped`. It is
sharded: each worker is given its own number and the total number of workers and processes the row
groups assigned to it, so the run can be spread over as many workers as are available and resumed
after an interruption. The model is addressed through `MODEL_PATH` in the environment.

The Python steps read the same variables from the environment, so the same
`source` line is all they need:

```bash
python anchor/12_prevent_compute.py
```

The pipeline expects the table and column names of a Stanford EHR export. Every export table,
column and coded value it relies on is listed in [SOURCE_SCHEMA.md](SOURCE_SCHEMA.md); adapting the
pipeline to another export means reviewing that list.
