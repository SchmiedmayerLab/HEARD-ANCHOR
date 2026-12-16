<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# Tables

The scripts in `tables/` produce the cells of the tables of the paper from the outputs of the
pipelines and of the analysis scripts. Like `analysis/`, they belong to this study rather than to
the pipelines, and they run in the order of their numbers in the environment of
`analysis/requirements.txt`. The scripts that read from BigQuery take `PROJECT_ID` and
`WORK_DATASET` from the environment, like the pipelines. Each writes its table as CSV and prints
it as LaTeX rows.

| Script | Table |
|---|---|
| `tables/01_demographics.py` | the demographics of the panel by stage: patient-years, patients, age, sex, language and race, with the unrecorded counted; the column of all staged patients of one calendar year is the row of that year in `analysis/18_stage_mix.sql` |
| `tables/02_families.py` | the families ordered by size: clusters, clustered needs and their share |
| `tables/03_supplement_rows.py` | the rows of the four Supplement tables on the clusters: all clusters by family, the core and possible themes, the five readings of the CKM share, and the naming signals with the reason for each family |
| `tables/04_supplement_cells.py` | the cells of three Supplement tables: clinical contact by stage, the cross-sectional profiles as reported and standardised (six columns; the calendar-year column comes from `tables/05_calendar_year.py`), and the reproductive themes within age bands |
| `tables/05_calendar_year.py` | the calendar-year column of the table of standardised profiles |
