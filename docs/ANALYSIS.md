<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# Analysis

The scripts in `analysis/` produce the analyses reported in the paper. They are not part of the two
pipelines: ANCHOR and HEARD are meant to be reused on other data, while these scripts answer the
questions of this study on their outputs. They run in the order of their numbers, each on the
outputs of the pipelines and of the scripts before it.

They need Python 3.11 with the packages in `analysis/requirements.txt`. The scripts that read from
BigQuery take `PROJECT_ID` and `WORK_DATASET` from the environment, like the pipelines (16 also
`SOURCE_DATASET`, `YEAR_START` and `YEAR_END`, because it reads the source tables), and the
SQL files run like the pipeline's: `envsubst` fills the placeholders and `bq query` runs the result.

Some scripts address clusters by the names in the family file of this study, the manual family
assignment, because they reproduce the paper's readings of named themes. That file is `analysis/cluster_families.csv`, one row per cluster
with its name, family, alternative family, size and the basis of the assignment; it is what
`--families` takes. The map keeps all 115 clusters, and what is measured in its space stays
on 115; the analyses that count, rank or name themes read the two GLP-1 clusters, which differ by
brand rather than clinically, as one and run on 114 themes.

### Files

| File | Content |
|---|---|
| `analysis/01_episode_stage_export.py` | the stage and year of every included episode, from `episodes_staged` |
| `analysis/02_stage_trajectories.py` | follow-up per patient, the first observed stage against the last, and the volume per stage |
| `analysis/03_demographics_export.py` | birth date and sex per patient, from `cohort_base` and `cohort_sex` |
| `analysis/04_stage_composition.py` | whether the stages differ in what patients write about, against a split-half floor |
| `analysis/05_themes_114.py` | the cross-section's counts on 114 themes beside the 115 clusters: median theme, blood-pressure rank, rising and falling themes; writes the 114-theme table with each theme's share of every stage's clustered needs |
| `analysis/06_volume_by_stage.py` | clustered questions per patient-year at each stage, and the factor from stage 0 to stage 4 |
| `analysis/07_composition_by_age_sex.py` | how much of the stage differences is age and sex, by direct standardisation, with the reproductive themes among women within age bands |
| `analysis/08_cluster_pair_geometry.py` | the cosine between every pair of cluster centroids, with its rank and the two families |
| `analysis/09_per_stage_clustering.py` | each stage clustered on its own at matched size: the clusters it sustains, its noise, and how another stage's map places its texts |
| `analysis/10_thread_directions.sql` | the direction sequence of every thread: one-sided, one change of direction, or more |
| `analysis/11_episode_shape.sql` | the included episodes: threads per episode, their span, and how many are a single thread; all episodes and those in years without a stage; the messages of the included episodes |
| `analysis/12_message_length.sql` | patient messages by calendar year: their length and the time to a provider's reply |
| `analysis/13_episodes_per_year.py` | the included episodes per calendar year, and the split up to 2019 and from 2020 |
| `analysis/14_questions_per_period.py` | the questions of the clustering base up to 2019 and from 2020 |
| `analysis/15_cluster_reads.py` | readings from the cluster files: clinically defined against function-defined clusters, the largest clusters, emergent clusters, whether a family follows its dominant category, the embedding check, the answer status, and the example pair of the geometry |
| `analysis/16_contact_density.py` | clinical contacts and measurement days per patient-year by stage, and the stage profiles standardised on contact density |
| `analysis/17_ckm_relevance.py` | the CKM relevance of every theme under a rule fixed in advance, and its share of clustered needs per stage |
| `analysis/18_stage_mix.sql` | the stage mix per calendar year on a patient denominator, over the whole cohort and over the patients who wrote that year |
| `analysis/19_stage_pair_distances.py` | the distance between stage profiles for every pair of stages, per need and per patient-year, for the whole cohort and for the patients whose needs fall in two or more stages |
| `analysis/20_logistics_and_movers.py` | the five logistical themes per patient-year by stage, and the largest changes of share between stage 0 and stage 4 on 114 themes |
| `analysis/21_audit_draw.py` | the draw of episodes for the extraction audit, stratified by stage and length, with the cell sizes of the candidate pool |
| `analysis/22_audit_evaluation.py` | the extraction audit: each rater's judgements on the sample and reweighted to the corpus, by stage and length, and the agreement between two raters |
| `analysis/23_cluster_stage_test.py` | the chi-square statistic of the cluster-by-stage table, its degrees of freedom and p-value |
| `analysis/24_unclustered_ckm_share.py` | the CKM relevance of a random sample of the needs outside any cluster, with Wilson intervals, and the core CKM share of all needs |
| `analysis/25_cac_validation_sample.sql` | the stratified sample of coronary calcium reports for the validation of the score extraction, with the reading sheet, the key and the reports per stratum |
| `analysis/26_cac_validation.py` | sensitivity, specificity and predictive values of the score extraction at the threshold of 100, weighted to all reports, with bootstrap intervals |
| `analysis/27_cohort_flow.sql` | one row per patient of the export with the conditions the cohort flow counts |
| `analysis/27_cohort_flow.py` | the patients remaining after every step of the cohort flow and the patients each step removes, as distinct patients over one or two runs |
