#!/bin/bash
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#
# Example SLURM launcher for the extraction step. This file is not part of the
# pipeline and was not used to produce any result; it shows how the extraction
# runner is spread over several workers on a cluster. Every value below is a
# placeholder: partition, account, paths and resources depend on the site.
#
# The runner splits the corpus by row group and assigns row group i to worker
# i modulo N, so workers need no coordination. Each worker needs two things:
# its own number and the total number of workers. Here the number comes from
# the SLURM array task id, and the total is passed on the command line, so
# what is typed is what runs:
#
#   sbatch --array=0-15 run_shard.sbatch \
#       --num-nodes 16 --corpus /path/to/conversations.parquet --out-dir /path/to/shards
#
# The runner requires the total, so omitting it fails immediately instead of
# running a wrong split. Never run two different totals at the same time: the
# assignments overlap and the same row groups would be processed twice.
#
# Finished shards are skipped and output is written atomically, so an
# interrupted run can be resumed, and the number of workers can be changed
# between runs without losing work.

#SBATCH --job-name=extraction
#SBATCH --partition=PARTITION
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=2-00:00:00
#SBATCH --output=/path/to/logs/node%a.log

# One row group is held in memory per worker, so the memory request is modest.
# Check it against the per-user limit of the site: the number of workers times
# the memory request must stay under that limit.

set -eo pipefail

source /path/to/python-environment/bin/activate
cd /path/to/heard

# The runner reads the model from this variable; it points at a local copy of the model.
export MODEL_PATH=/path/to/model

echo "=== worker ${SLURM_ARRAY_TASK_ID} start on $(hostname) at $(date) | args: $* ==="
python 11_run_extraction.py --node-id "${SLURM_ARRAY_TASK_ID}" "$@"
echo "=== worker ${SLURM_ARRAY_TASK_ID} end at $(date) ==="
