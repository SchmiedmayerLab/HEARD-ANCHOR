<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# HEARD-ANCHOR

[![Build and Test](https://github.com/SchmiedmayerLab/HEARD-ANCHOR/actions/workflows/checks.yml/badge.svg)](https://github.com/SchmiedmayerLab/HEARD-ANCHOR/actions/workflows/checks.yml)
[![REUSE status](https://api.reuse.software/badge/github.com/SchmiedmayerLab/HEARD-ANCHOR)](https://github.com/SchmiedmayerLab/HEARD-ANCHOR/actions/workflows/repository-standards.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/SchmiedmayerLab/HEARD-ANCHOR/blob/main/LICENSE.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25262005.svg)](https://doi.org/10.5281/zenodo.25262005)

Patients use portal messages to ask their care teams for help between visits. To study how
those needs vary by disease stage, we link two sources of information. HEARD extracts individual
needs from the conversations. ANCHOR assigns an annual stage from the electronic health record.

![HEARD extracts needs from portal conversations. ANCHOR assigns annual CKM stages. The two records are linked by patient and year.](docs/overview.png)

**Figure 1. Study overview.** HEARD (blue) groups messages into episodes. A locally hosted
language model lists each need in an episode and records it in five fields. HEARD then groups
similar needs into themes. ANCHOR (red) applies the cardiovascular-kidney-metabolic (CKM)
guideline to the structured health record for each calendar year. Linking each episode to the
patient’s stage in the year the episode began lets us compare needs across stages.
The lower part previews the results by stage. The example message, extracted record and patient
are fictional.

## Methods

ANCHOR assigns one CKM stage per patient per year, while HEARD can identify several needs
in a single conversation.

### ANCHOR

```mermaid
---
config:
  flowchart:
    curve: monotoneX
    padding: 9
    nodeSpacing: 16
    rankSpacing: 30
    wrappingWidth: 350
---
flowchart LR
    accTitle: From clinical records to annual CKM stages
    accDescr: Patients with an index stage and a portal advice request enter the cohort. At each year end, cumulative diagnoses and recent measurements inform a new CKM assessment.
    Index["Clinical record<br/>Index stage 0–4"]:::anchor
    Portal["Patient portal<br/>Medical advice<br/>request"]:::step
    Index & Portal --> Cohort["Reassess each<br/>eligible patient<br/>at year end"]:::step
    Cohort --> History["Chronic diagnoses<br/>to date"]:::step
    Cohort --> Window["Labs, vitals and<br/>medications over<br/>24 months"]:::step
    History & Window --> Rules["Apply CKM criteria<br/>with PREVENT risk,<br/>biomarkers and<br/>vascular findings"]:::step
    Rules --> Annual["Annual stage<br/>0–4 or<br/>UNCODABLE"]:::anchor
    classDef step fill:#F4F6F8,stroke:#95A4B2,color:#213544,rx:5,ry:5
    classDef anchor fill:#FBEAE6,stroke:#B15545,color:#762D24,rx:5,ry:5
```

ANCHOR (ANnually-anchored CHronological Ordering of Risk) assigns a clinical stage at a
patient-specific index date and at the end of each calendar year. Applying the same criteria
at successive dates gives each patient a history of stages that can be linked to dated events.
The [ANCHOR guide](anchor/README.md) includes a vertical diagram and describes the clinical
inputs, time windows and stage assignments.

### HEARD

```mermaid
---
config:
  flowchart:
    curve: monotoneX
    padding: 9
    nodeSpacing: 16
    rankSpacing: 30
    wrappingWidth: 350
---
flowchart LR
    accTitle: From portal conversations to themes
    accDescr: HEARD links episodes to annual stages, extracts and checks individual needs, then clusters distinct questions. Reviewers name the themes.
    Threads["Link threads by<br/>time, direction<br/>and subject"]:::heard
    Stage["Annual stages<br/>from ANCHOR"]:::anchor
    Threads & Stage --> Episodes["Keep episodes<br/>with stage 0–4<br/>in the start year"]:::step
    Episodes --> Extract["Extract needs<br/>and replies.<br/>Exclude prompt<br/>leakage."]:::heard
    Extract --> Text["Embed distinct<br/>questions, then<br/>apply UMAP<br/>and HDBSCAN"]:::step
    Extract --> Records["Keep each need<br/>linked to its<br/>episode"]:::step
    Text & Records --> Review["Map labels to<br/>each need for<br/>manual theme<br/>naming"]:::heard
    classDef step fill:#F4F6F8,stroke:#95A4B2,color:#213544,rx:5,ry:5
    classDef anchor fill:#FBEAE6,stroke:#B15545,color:#762D24,rx:5,ry:5
    classDef heard fill:#E4F3FA,stroke:#377FA4,color:#104D70,rx:5,ry:5
```

HEARD (Health-need Extraction And Retrieval from Dialogue) reconstructs conversations across
message threads. For each need, it records the care team’s reply and whether the question was
answered, deferred or left unanswered. The [HEARD guide](heard/README.md) includes a vertical
diagram and describes how the pipeline builds episodes, extracts needs and identifies recurring themes.

## CKM study

The study applies ANCHOR to a Stanford Health Care electronic health record export in BigQuery
and HEARD to patient portal messages from the same cohort. The patient records and messages
are restricted. Model weights are obtained separately.

The [execution guide](docs/EXECUTION.md) covers access, hardware and setup. To use another
institution’s export, compare its fields and coded values with the [source schema](docs/SOURCE_SCHEMA.md).
The [pipeline guide](docs/PIPELINE.md) lists the steps in execution order, and the
[study record](studies/ckm/README.md) documents the CKM parameters and input checks.

The [manuscript index](docs/MANUSCRIPT.md) maps the figures and tables to the
[analyses](docs/ANALYSIS.md), [figure scripts](docs/FIGURES.md), [table scripts](docs/TABLES.md)
and manual inputs.

## Related manuscript

Please cite both the software and the manuscript when using these methods.

Matthias C. Lutz, Jimin Hwang, Sulaiman Somani, Summer Ngo, Eleni Linos, Daniel S. Kim,
Alexander T. Sandhu, David J. Maron, Euan Ashley, Bjoern M. Eskofier, Fatima Rodriguez,
and Paul Schmiedmayer. *Extracting what patients need from portal messages across cardiovascular-kidney-metabolic
stages*. [BibTeX](docs/manuscript.bib).

```bibtex
@unpublished{lutzPortalMessages,
  author = {Lutz, Matthias C. and Hwang, Jimin and Somani, Sulaiman and Ngo, Summer and
            Linos, Eleni and Kim, Daniel S. and Sandhu, Alexander T. and Maron, David J. and
            Ashley, Euan and Eskofier, Bjoern M. and Rodriguez, Fatima and Schmiedmayer, Paul},
  title = {Extracting what patients need from portal messages across
           cardiovascular-kidney-metabolic stages},
  note = {Manuscript}
}
```

## Contributing

Contributions to this project are welcome. Please make sure to read the [contribution guidelines](https://github.com/SchmiedmayerLab/.github/blob/main/CONTRIBUTING.md) and the [contributor covenant code of conduct](https://github.com/SchmiedmayerLab/.github/blob/main/CODE_OF_CONDUCT.md) first. You can find a list of contributors in the [CONTRIBUTORS.md](CONTRIBUTORS.md) file.

## License

This project is licensed under the MIT License. See [LICENSE.md](LICENSE.md) for more information.

## Citation

If you use this software, please cite it using the metadata in [CITATION.cff](CITATION.cff), which GitHub surfaces through the [*Cite this repository*](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-citation-files) button.

## Our Research

For more information, visit the [Schmiedmayer Lab GitHub organization](https://github.com/SchmiedmayerLab).

![Schmiedmayer Lab](https://raw.githubusercontent.com/SchmiedmayerLab/.github/main/assets/footer-light.png#gh-light-mode-only)
![Schmiedmayer Lab](https://raw.githubusercontent.com/SchmiedmayerLab/.github/main/assets/footer-dark.png#gh-dark-mode-only)
