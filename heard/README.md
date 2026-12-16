<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# HEARD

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
    accTitle: From portal conversations to themes
    accDescr: HEARD links episodes to annual stages, extracts and checks individual needs, then clusters distinct questions. Reviewers name the themes.
    Threads["Link threads by time,<br/>direction and subject"]:::heard
    Stage["Annual stages<br/>from ANCHOR"]:::anchor
    Threads & Stage --> Episodes["Keep episodes with stage 0–4<br/>in the year the episode began"]:::step
    Episodes --> Extract["Extract needs and replies from cleaned<br/>transcripts with a local language model"]:::heard
    Extract --> Check["Exclude episodes with reply text<br/>copied from prompt examples"]:::step
    Check --> Text["Embed distinct questions<br/>Reduce with UMAP<br/>Cluster with HDBSCAN"]:::step
    Check --> Records["Keep each need<br/>linked to its<br/>original episode"]:::step
    Text & Records --> Labels["Map cluster labels back to each need"]:::step
    Labels --> Review["Reviewers name themes and<br/>group them into families"]:::heard
    classDef step fill:#F4F6F8,stroke:#95A4B2,color:#213544,rx:5,ry:5
    classDef anchor fill:#FBEAE6,stroke:#B15545,color:#762D24,rx:5,ry:5
    classDef heard fill:#E4F3FA,stroke:#377FA4,color:#104D70,rx:5,ry:5
```

HEARD (Health-need Extraction And Retrieval from Dialogue) identifies the needs patients express
in portal conversations. A patient can raise several needs in one message or describe one need
across several threads.

## Conversation episodes

HEARD starts with medical advice requests from the [ANCHOR cohort](../anchor/README.md).
It [reconstructs threads](02_threads.sql) from message and parent identifiers, then uses
[time gaps and message direction](03_episode_thread_map.sql) and [subject lines](04_episode_transition_test.sql)
to decide which threads belong to the same episode. Thread identifiers must be unique across
patients. Check the [messaging fields](../docs/SOURCE_SCHEMA.md#heard-messaging-fields) before
assembling conversations.

The [stage assignment](06_episodes_staged.sql) uses the year the episode began. HEARD assembles
a transcript for episodes with an assigned stage and removes quoted history before extraction.

## Individual needs

The [extraction prompt](extraction_prompt.py) asks a locally hosted language model to list
each need, then record the patient’s question, the specifics they mentioned, the type of need,
the care team’s answer and the answer status. The [extraction runner](11_run_extraction.py)
processes one group of episodes at a time. Follow the [study checks](../studies/ckm/README.md) to verify
the model files before extraction and the completed shards before merging. Treat transcripts, extracted text and review samples as sensitive.

## Themes

HEARD [embeds distinct questions](18_embed_questions.py), reduces the embeddings to ten dimensions
with [UMAP](20_umap_layout.py) and [clusters them with HDBSCAN](24_final_clustering.py).
Each occurrence of the same normalized question receives the same label. Questions outside
the clusters remain identifiable in the output.

Reviewers use [sample questions, keywords and question types](27_cluster_evidence.py) to name
clusters and group them into families. A new corpus requires its own review. The
[pipeline guide](../docs/PIPELINE.md#heard) describes how to choose the clustering parameters
and assess stability.
