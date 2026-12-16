<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# ANCHOR

```mermaid
---
config:
  flowchart:
    curve: monotoneY
    padding: 7
    nodeSpacing: 16
    rankSpacing: 23
    wrappingWidth: 350
---
flowchart TD
    accTitle: From clinical records to annual CKM stages
    accDescr: Patients with an index stage and a portal advice request enter the cohort. At each year end, cumulative diagnoses and recent measurements inform a new CKM assessment.
    Index["Clinical record<br/>Index stage 0–4"]:::anchor
    Portal["Patient portal<br/>Medical advice request"]:::step
    Index & Portal --> Cohort["Reassess the cohort at each year end"]:::step
    Cohort --> History["Chronic diagnoses<br/>to date"]:::step
    Cohort --> Window["Labs, vitals and medications<br/>over 24 months"]:::step
    History & Window --> Rules["Apply CKM rules using PREVENT risk,<br/>biomarkers and vascular findings"]:::step
    Rules --> Annual["Stage 0–4 or UNCODABLE<br/>for each patient and year"]:::anchor
    classDef step fill:#F4F6F8,stroke:#95A4B2,color:#213544,rx:5,ry:5
    classDef anchor fill:#FBEAE6,stroke:#B15545,color:#762D24,rx:5,ry:5
```

ANCHOR (ANnually-anchored CHronological Ordering of Risk) assigns a stage from structured
electronic health records. In the cardiovascular-kidney-metabolic (CKM) study, it applies the
same guideline criteria at two time scales.

## Index date and annual stages

The [index date](06_cohort_index_dates.sql) is the later of the most recent confirmed encounter
and the last contact with recorded vital signs. The [index assessment](16_cohort_ckm_staged.sql)
produces one row per patient in `cohort_ckm_staged`. The [analytic cohort](17_cohort_analytic.sql)
includes patients with a stage from 0 to 4 and at least one portal medical advice request.

For each patient in that cohort, ANCHOR repeats the assessment at the end of each configured
year. The [annual criteria](18_cohort_ckm_year_criteria.sql) carry chronic diagnoses forward
from their recorded start dates and reassess measurements and medication activity over a
24-month window. The [pipeline guide](../docs/PIPELINE.md#anchor) describes the layers and the
annual inputs.

## Linking stages to events

The [annual staging query](23_cohort_ckm_staged_by_year.sql) writes one row per patient and
year to `cohort_ckm_staged_by_year`. Each row includes the stage and the criteria behind it.
`UNCODABLE` distinguishes insufficient information from stage 0.

[HEARD](../heard/README.md) joins this table on patient identifier and the year a conversation
began. The stage describes the patient at the end of that year.

See the [source schema](../docs/SOURCE_SCHEMA.md) for field definitions and the
[execution guide](../docs/EXECUTION.md) for the order of BigQuery and Python steps.
