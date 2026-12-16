<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# Figures

The scripts in `figures/` draw the figures of the paper from the outputs of the pipelines and of
the analysis scripts. Like `analysis/` and `tables/`, they belong to this study rather than to
the pipelines. Each takes its inputs and its output as arguments and names its inputs in its
header; the cohort flow and the staging of one constructed person carry what they draw in the
script and read no file. The scripts run in the environment of
`figures/requirements.txt`, except `figures/01_umap_2d.py`, which runs in the environment of
`heard/requirements-vllm.txt` like `heard/20_umap_layout.py`.

Every figure is written as PNG at 600 dpi and as PDF with the fonts embedded, at the print width
given in the script's header and without a title in the image. Type is 7 pt in Arial,
Helvetica, Liberation Sans or Arimo, whichever is installed first. Each script checks its layout before it
writes the figure and stops rather than write one that fails a check, such as a text that lies
outside the figure or overlaps another.

| Script | Figure |
|---|---|
| `figures/01_umap_2d.py` | the two-dimensional layout of the question embeddings for the landscape, from the neighbour graph of the ten-dimensional layout; not a figure itself but the map that `02_landscape.py` draws |
| `figures/02_landscape.py` | the landscape of needs: a sample of the clustered need texts on the map, coloured by family, with the families beside it and the ten largest clusters below it |
| `figures/03_stage_profiles.py` | the need profile of each stage: the sample of the landscape drawn once per stage, the strength of colour set by a theme's share at the stage against its share across all stages |
| `figures/04_core_themes.py` | the core CKM themes by stage as a table of shaded cells, each holding the theme's share of the stage's clustered needs, with the row of all core themes below |
| `figures/05_trajectories.py` | every patient's first stage to last, as ribbons between the stages (a), and the stage composition of the messaging cohort by calendar year (b) |
| `figures/06_year_layer.py` | the year-layered staging of one constructed person: the stage per calendar year, the lookback of one anchor and the messages below, each coloured by the stage of its year |
| `figures/07_overview.py` | the study at a glance: HEARD and ANCHOR as two rows of steps, their link by patient and calendar year, and the results by stage below, with the maps cut from the renders of `02_landscape.py` and `03_stage_profiles.py` |
| `figures/08_cohort_flow.py` | the cohort flow: the patients remaining at each step of the cohort construction and the patients excluded at each step, with the reasons; the counts are those of `analysis/27_cohort_flow.py`, as the study reports them |
