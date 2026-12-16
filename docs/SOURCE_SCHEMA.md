<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# Source schema

The pipeline reads the following tables of the EHR export in `${SOURCE_DATASET}`. The table lists
every column the code relies on, the files that read it, the type or the coded values the code
expects, and whether a column is only carried into a derived table without being used by the
pipeline. Adapting the pipeline to another export means checking every row of this list.

## HEARD messaging fields

[Message assembly](../heard/01_messages.sql) reads the following fields in addition to the
ANCHOR messaging keys below. The [thread query](../heard/02_threads.sql) groups each patient's
messages by parent identifier, falling back to the message identifier for a root.

| Fields | Meaning |
| --- | --- |
| `message_id`, `parent_message_id` | Message key and parent key in the same identifier space |
| `created_time`, `to_or_from_pat` | Timestamp and direction, `From Patient` or `To Patient` |
| `line`, `msg_txt` | Line order and text fragments concatenated within a message |
| `subject`, `pat_enc_csn_id`, `provider_name`, `routing_department_name` | Subject, encounter key, provider and routing department |

Before running HEARD, check that every `COALESCE(parent_message_id, message_id)` is non-null
and belongs to exactly one patient across the entire input. Both [episode assignment](../heard/05_episodes.sql)
and [conversation assembly](../heard/09_episode_conversations.sql) join on this key alone.
If identifiers are local to a patient or site, map both message and parent keys consistently
to globally unique identifiers in the source views. Recheck for collisions before processing text.

## ANCHOR tables and columns

| Table | Column | Read by | Expected type or values |
|---|---|---|---|
| patients | pat_map_id | 01, 11, 21 | patient key, one row per patient |
| patients | birth_date | 01, 21 | DATE or DATETIME |
| patients | is_valid_pat_yn | 01 | `'Y'` marks a valid record |
| patients | deceased | 01 | NULL or a value other than `'Y'`, `'Yes'` for living patients |
| patients | legal_sex, sex_assigned_at_birth | 07, 08, 18 | `female`, `f`, `male`, `m` after lower-casing |
| patients | canonical_race | 01, 07, 18 | `'Asian'` selects the lower BMI threshold; `'Unknown'` is flagged |
| patients | recent_conf_enc | 06 | DATETIME of the most recent confirmed encounter |
| patients | bmi | 01, 11 | numeric, patient-level BMI |
| patients | gender, canonical_ethnicity, ethnic_background, recent_ht_in_cms, recent_wt_in_kgs, death_date, intrptr_needed_yn, language | 01 | carried into `cohort_base` only |
| messaging | pat_map_id | 01, 17 | patient key |
| messaging | message_type | 17 | `'Patient Medical Advice Request'` marks a medical advice request |
| diagnosis | pat_map_id, icd10 | 02, 09, 15, 18 | ICD-10-CM code with the dot, for example `N18.4` |
| diagnosis | noted_date | 07 | DATETIME; anchor for the patient-level diagnosis flags |
| diagnosis | start_date | 18, 21 | DATETIME; anchor for the year-level diagnosis flags |
| diagnosis | dx_name, resolved_date, end_date, problem_status, chronic | 02 | carried into `cohort_dx_long` only |
| lab_result | pat_map_id, loinc_code, base_name, lab_name | 03, 10, 20 | STRING; `'NOLOINC'` marks a missing LOINC code; the base-name codes in 03 are site specific |
| lab_result | ord_num_value | 03, 07, 10, 11, 18, 20, 21 | numeric result in %, mg/dL, mg/g, pg/mL or ng/L depending on the analyte |
| lab_result | reference_unit | 07, 10, 18, 20 | `ml/min/1.73...` for eGFR, `pg/m...` for NT-proBNP, `ng/l` for high-sensitivity troponin, after lower-casing |
| lab_result | result_time | 03, 07, 10, 11, 18, 20, 21 | DATETIME |
| lab_result | ordering_mode | 10, 20 | `'outpatient'` after lower-casing marks ambulatory results |
| lab_result | ord_value, result_flag | 03 | carried into `cohort_lab_panel` only |
| pharmacy | pat_map_id, med_description, pharm_class_name, thera_class_name | 04, 11, 21 | STRING; class names as used by the medication class patterns in 04 |
| pharmacy | order_time, discon_time | 04, 07, 18, 21 | DATETIME |
| pharmacy | order_status | 07, 18, 21 | `'Canceled'`, `'Discontinued'`, `'Suspend'` mark inactive orders |
| pharmacy | start_time, end_time, order_class, ordering_mode, route, sig | 04 | carried into `cohort_med_long` only |
| encounters | pat_map_id, pat_enc_csn_id | 05, 07, 18 | patient key, encounter key |
| encounters | contact_date | 05, 06, 07, 11, 18, 21 | DATETIME |
| encounters | enc_type | 07, 11, 18, 21 | `'Office Visit'` marks office visits; `'Erroneous Encounter'`, `'Erroneous Telephone Encounter'` are excluded |
| encounters | bp_systolic, bp_diastolic | 05, 07, 11, 18, 21 | numeric, mmHg |
| encounters | bmi | 05 | numeric or a string castable to FLOAT64 |
| encounters | weight | 05 | any; a row with a weight and no other vitals is kept |
| encounters | pt_class, appt_type, height, pulse, dept_id | 05 | carried into `cohort_vitals_long` only |
| smartform | pat_map_id, concept_name, smrtdta_elem_value, cur_value_datetime | 09 | `concept_name` equal to the tobacco status concept used in 09; values containing `current every day` or `current some day` mark current smoking; DATETIME |
| flowsheet | pat_map_id, row_disp_name, meas_value | 09 | `row_disp_name` equal to `are you a smoker?` after lower-casing; values starting with `yes` or containing `current`, `every day`, `some day` mark current smoking |
| flowsheet | pat_map_id, template, row_disp_name | 14, 19 | STRING; the template and row names of the lower extremity assessment that records the ankle-brachial index, one row per leg; site specific |
| flowsheet | meas_value | 14, 19 | STRING; read as a number only when the cell holds a single number, kept from 0.2 to 2.0 |
| flowsheet | recorded_time | 14, 19 | DATETIME; the measurement time |
| radiology | pat_map_id, description, report | 13 | STRING; free-text report |
| radiology | proc_start_time, result_time, rpt_final_dttm, ordering_date | 13 | DATETIME, one shared type; the first non-null value is the scan date |
| radiology | pat_enc_csn_id | 13 | carried into `cohort_cac_reports` only |

## Direct reads of the export outside the source layer

Beyond the four source-layer tables (02 to 05), these files read the export directly:

| File | Export table | Purpose |
|---|---|---|
| `anchor/09_cohort_smoking.sql` | smartform, flowsheet, diagnosis | tobacco status and nicotine dependence |
| `anchor/10_cohort_prehf_biomarker.sql` | lab_result | cardiac biomarkers, which are not part of the laboratory panel |
| `anchor/11_cohort_prevent_input.sql` | patients | patient-level BMI as a fallback |
| `anchor/13_cohort_cac_reports.sql` | radiology | calcium scoring reports |
| `anchor/14_cohort_cac_abi.sql` | flowsheet | ankle-brachial index measurements |
| `anchor/15_cohort_dx_lifetime.sql` | diagnosis | atrial fibrillation and kidney failure over the whole record |
| `anchor/17_cohort_analytic.sql` | messaging | medical advice requests |
| `anchor/18_cohort_ckm_year_criteria.sql` | diagnosis | atrial fibrillation and kidney failure per year |
| `anchor/19_cohort_cac_abi_by_year.sql` | flowsheet | ankle-brachial index measurements per year |
| `anchor/20_cohort_prehf_by_year.sql` | lab_result | cardiac biomarkers per year |
| `anchor/21_cohort_prevent_input_by_year.sql` | patients | birth date for the age at the anchor |

The [contact density analysis](../analysis/16_contact_density.py) also reads encounters directly.
Check the local `enc_type` values against its `CLIN`, `MD` and `COMM` lists before comparing counts.

## Coded values produced by the pipeline

The source layer assigns these codes; later files read them.

| Column | Values |
|---|---|
| `cohort_dx_long.ckm_category` | `CVD_ihd`, `CVD_heart_failure`, `CVD_stroke`, `CVD_pad`, `CVD_revascularization`, `CVD_atrial_fibrillation`, `CKD_g4`, `CKD_kidney_failure`, `CKD_dialysis`, `CKD_transplant`, `CKD_moderate`, `RISK_hypertension`, `RISK_type2_diabetes`, `RISK_hypertriglyceridemia`, `RISK_metabolic_syndrome`, `RISK_prediabetes`, `RISK_overweight`, `RISK_obesity`, `INFO_pregnancy`, `INFO_dyslipidemia_other`, `INFO_masld`, `INFO_t1d`, `INFO_tobacco`, `INFO_sleep_apnea` |
| `cohort_lab_panel.ckm_lab` | `hba1c`, `egfr`, `creatinine_serum`, `uacr`, `urine_microalbumin`, `tc`, `hdl`, `ldl`, `triglycerides`, `glucose` (fasting), `ogtt_2h`, `alt`, `ast`, `serum_albumin` |
| `cohort_med_long.ckm_med_class` | `antihypertensive`, `antidiabetic`, `lipid_lowering`, `antiplatelet`, `tobacco_cessation` |
| `cohort_sex.sex` | `F`, `M`, NULL |
| `ckm_stage` | `Stage_0`, `Stage_1`, `Stage_2`, `Stage_3`, `Stage_4`, `UNCODABLE` |
| `stage_4ab` | `Stage_4a`, `Stage_4b` (in `cohort_analytic` otherwise the stage, in `cohort_ckm_staged_by_year` otherwise NULL) |
