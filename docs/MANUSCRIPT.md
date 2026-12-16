<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->
# Manuscript figures, tables and analyses

The numbers below refer to *Extracting what patients need from portal messages across
cardiovascular-kidney-metabolic stages*. Script numbers indicate execution order.
The links identify source code and manual inputs. The reported counts come from the manuscript.
Recomputing them requires access to the restricted study data.

## Main figures and table

| Item | Source |
| --- | --- |
| Figure 1. Study overview | [Overview](../figures/07_overview.py) draws the two workflows, their link and the results by stage. It takes its maps from the renders of Figures 2 and 3, its values from [volume by stage](../analysis/06_volume_by_stage.py) and the [theme table](../analysis/20_logistics_and_movers.py). |
| Figure 2. Landscape of needs | [Two-dimensional layout](../figures/01_umap_2d.py) and [landscape](../figures/02_landscape.py) display 600,000 sampled distinct texts. The study used ten dimensions for clustering. |
| Figure 3. Need profile of each stage | [Stage profiles](../figures/03_stage_profiles.py) draws the Figure 2 sample once per stage and shades each theme by its share at the stage against its share across all stages, from the [theme table](../analysis/20_logistics_and_movers.py). |
| Figure 4. Core CKM themes | [Core themes](../figures/04_core_themes.py) draws the share of each core theme per stage from the [theme table](../analysis/20_logistics_and_movers.py). [CKM relevance](../analysis/17_ckm_relevance.py) holds the classification. |
| Figure 5. Cohort flow | [Cohort flow](../figures/08_cohort_flow.py) draws the counts and checks their arithmetic. The counts come from the [patient table](../analysis/27_cohort_flow.sql) and its [counting step](../analysis/27_cohort_flow.py) and are entered in the figure script. |
| Figure 6. Annual staging | [Year layer](../figures/06_year_layer.py) illustrates the 24-month lookback and annual stage assignment for a constructed patient. |
| Table 1. Staging criteria | The table summarizes [index-date criteria](../anchor/07_cohort_ckm_criteria.sql), [index-date staging](../anchor/16_cohort_ckm_staged.sql), [annual criteria](../anchor/18_cohort_ckm_year_criteria.sql) and [annual staging](../anchor/23_cohort_ckm_staged_by_year.sql). The [pipeline guide](PIPELINE.md) lists the upstream inputs. |

## Results

| Section | Source |
| --- | --- |
| Extracting patient needs at scale | [Question table](../heard/17_question_table.py), [final clustering](../heard/24_final_clustering.py), [audit evaluation](../analysis/22_audit_evaluation.py), [seed stability](../heard/25_seed_stability.py) and [partition comparisons](../heard/26_stability_decomposition.py). |
| The needs of CKM patients | [Family summaries](../tables/02_families.py), [cluster readings](../analysis/15_cluster_reads.py), [CKM relevance](../analysis/17_ckm_relevance.py) and the [share across all needs](../analysis/24_unclustered_ckm_share.py). |
| Each CKM stage has its own need profile | [Theme counts](../analysis/05_themes_114.py), [largest changes and logistical themes](../analysis/20_logistics_and_movers.py), [stage-pair distances](../analysis/19_stage_pair_distances.py), [split-half profiles](../analysis/04_stage_composition.py), [age and sex](../analysis/07_composition_by_age_sex.py), [clinical contact](../analysis/16_contact_density.py) and [volume by stage](../analysis/06_volume_by_stage.py). |

## Methods

| Item | Source |
| --- | --- |
| Threads and episodes | [Thread directions](../analysis/10_thread_directions.sql), [transition test](../heard/04_episode_transition_test.sql) and [episode shape](../analysis/11_episode_shape.sql). |
| Extraction | [Extraction checks](../heard/13_extraction_qa.py), [example screening](../heard/14_leak_census.py) and [exclusion list](../heard/15_leak_exclusion_list.py). |
| Clustering | [Resolution sweep](../heard/21_cluster_sweep.py), [sweep summary](../heard/22_sweep_summary.py) and [cluster inspection](../heard/23_cluster_inspection.py). |
| Reporting approach | [Chi-square of the cluster-by-stage table](../analysis/23_cluster_stage_test.py). |

## Supplementary material

| Item | Source |
| --- | --- |
| Note 1, Table 1 and Fig. 1. Cohort | [Demographics](../tables/01_demographics.py), [stage trajectories](../analysis/02_stage_trajectories.py), [episodes per year](../analysis/13_episodes_per_year.py), [needs per period](../analysis/14_questions_per_period.py), [message length](../analysis/12_message_length.sql), [stage mix by year](../analysis/18_stage_mix.sql) and the [trajectory figure](../figures/05_trajectories.py). |
| Note 2 and Tables 2 and 3. Extraction audit | [Sample selection](../analysis/21_audit_draw.py) and [evaluation](../analysis/22_audit_evaluation.py) use 15 strata. Two physicians rated 301 needs in 163 episodes. The ratings are separate inputs. |
| Note 3, Table 4 and Data 2. Cluster naming | [Cluster evidence](../heard/27_cluster_evidence.py) supports the [manual assignments](../analysis/cluster_families.csv). [Supplementary rows](../tables/03_supplement_rows.py) omit example needs. [Cluster pairs](../analysis/08_cluster_pair_geometry.py) gives the distances between clusters. [Per-stage clustering](../analysis/09_per_stage_clustering.py) analyzes each stage separately. |
| Table 5. CKM relevance | [Relevance analysis](../analysis/17_ckm_relevance.py) and [supplementary rows](../tables/03_supplement_rows.py) cover clustered needs. The [share across all needs](../analysis/24_unclustered_ckm_share.py) adds a classified sample of 400 unclustered needs; the classifications are a separate input. |
| Note 4 and Table 6. Standardization | [Standardized profiles](../tables/04_supplement_cells.py), [calendar-year column](../tables/05_calendar_year.py) and [stage-pair distances](../analysis/19_stage_pair_distances.py). |
| Table 7. Clinical contact | [Contact density](../analysis/16_contact_density.py) and [contact summaries](../tables/04_supplement_cells.py). |
| Table 8. Reproductive themes | [Age and sex analysis](../analysis/07_composition_by_age_sex.py) and [age-band rows](../tables/04_supplement_cells.py). |
| Note 5 and Tables 9 and 10. Reporting | The RECORD and TRIPOD-LLM checklists are part of the supplement. |
| Note 6. Clinical criteria | [Calcium extraction](../anchor/13_cohort_cac_reports.sql), [annual biomarkers](../anchor/20_cohort_prehf_by_year.sql) and [annual PREVENT calculation](../anchor/22_prevent_by_year.py). The validation of the calcium extraction uses the [report sample](../analysis/25_cac_validation_sample.sql) and its [evaluation](../analysis/26_cac_validation.py); the manual reading is a separate input. |
| Data 1. Extraction prompt | [Prompt source](../heard/extraction_prompt.py) and [extraction runner](../heard/11_run_extraction.py) assemble the system instructions, six worked examples and the user message. |

## Analysis denominators

- [Episode staging](../heard/06_episodes_staged.sql) uses the year in which the episode starts,
  including when an episode crosses a calendar-year boundary.
- The manuscript reports 19,591,683 needs from 603,327 patients, including 12,335,676 needs
  in 115 clusters across 13 families. The [question table](../heard/17_question_table.py)
  excludes episodes with prompt leakage and retains rows without a canonical question.
  [Cluster assignment](../heard/24_final_clustering.py) marks unmatched texts as `-2` and noise
  as `-1`. [Period counts](../analysis/14_questions_per_period.py) compare unmatched labels with
  empty texts.
- [Seed stability](../heard/25_seed_stability.py) and [partition comparisons](../heard/26_stability_decomposition.py)
  compare distinct texts. [Split-half profiles](../analysis/04_stage_composition.py) retain the original
  clusters. [Theme rankings](../analysis/05_themes_114.py) and [stage-pair distances](../analysis/19_stage_pair_distances.py)
  combine two GLP-1 clusters into one theme, giving 114 themes.
- [Volume by stage](../analysis/06_volume_by_stage.py) counts clustered needs over all
  patient-years in the joined panel, including years with only unclustered needs. The manuscript
  reports 2,035,092 patient-years with at least one extracted need. Split-half profiles require
  at least one clustered need in a patient-year.
