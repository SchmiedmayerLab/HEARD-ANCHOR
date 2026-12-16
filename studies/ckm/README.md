<!--

This source file is part of the HEARD-ANCHOR open-source project

SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)

SPDX-License-Identifier: MIT

-->

# CKM study inputs and checks

[Study parameters](parameters.toml) record the sources for the observation years, models and
clustering settings. Pipeline commands take their own arguments. The years in the example
environment are illustrative. The cohort query evaluates age with `CURRENT_DATE()` at execution
time. The export date and the date used to select adults are part of the run records.

## Model and prompt identity

The [SHA-256 list](extraction.sha256) covers the eight weight files, index, tokenizer and
configuration at the extraction revision in [the model specification](../../heard/requirements-vllm.txt).
Weight and tokenizer digests come from the registry's LFS metadata. The other digests cover the
files at that revision. From the repository root, check a separately obtained local snapshot on Linux.

```bash
manifest="$PWD/studies/ckm/extraction.sha256"
(cd "${MODEL_PATH:?Set MODEL_PATH to the local model directory}" && sha256sum --strict -c "$manifest")
```

A match identifies the listed files; the model files of the study's run match the list. The
[embedding script](../../heard/18_embed_questions.py) loads the model at the revision in the
study record. The system instructions, six example exchanges and user template
in the [prompt module](../../heard/extraction_prompt.py) correspond to Supplementary Data 1 and
to the prompt file of the extraction run.

## Extraction completeness

Use an empty shard directory for each distinct corpus, prompt, model or settings combination.
Resume only an interrupted run with identical inputs. Step 11 skips existing files and step 12
can continue after a missing shard warning. After all workers stop, run this check in the
[analysis environment](../../analysis/requirements-lock.txt) before merging, using the original
corpus file and the worker output directory. Keep both in restricted storage.

```bash
python studies/ckm/check_shards.py --corpus "${CORPUS:?}" --shard-dir "${SHARDS:?}"
```

Proceed to step 12 only after success. The check compares shard membership and ordered episode,
patient and direction columns with every source row group. It checks episode uniqueness across
the corpus in memory. Keep hashes of the input corpus, prompt and run configuration in the
authorized workspace.
