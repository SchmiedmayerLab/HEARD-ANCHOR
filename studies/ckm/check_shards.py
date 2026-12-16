#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Check a finished HEARD run against the exact corpus used for extraction."""

import argparse
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq


class IntegrityError(ValueError):
    """A mismatch that can be reported without disclosing row contents."""


def check_shards(corpus, directory):
    with pq.ParquetFile(corpus) as source:
        expected = [directory / f"shard_{i:04d}.parquet" for i in range(source.num_row_groups)]
        actual = set(directory.glob("shard_*.parquet"))
        if not source.metadata.num_rows or set(expected) != actual:
            raise IntegrityError("Empty corpus or unexpected shard set. Check worker completion.")

        # Step 11 preserves source order and converts both identifiers to strings.
        columns = ["final_episode_id", "pat_map_id", "both_direction"]
        for i, path in enumerate(expected):
            group = source.read_row_group(i, columns=columns)
            with pq.ParquetFile(path) as shard:
                result = shard.read(columns=columns)
            for name in columns:
                original = group[name]
                observed = result[name]
                dtype = "int64" if name == "both_direction" else "string"
                if original.null_count or not original.cast(dtype).equals(observed.cast(dtype)):
                    raise IntegrityError(f"Shard {i} differs from its corpus row group in {name}.")

    # Check across row groups as well. Keep identifiers in memory and out of logs.
    with duckdb.connect(config={"temp_directory": ""}) as db:
        count, unique = db.execute(
            "SELECT count(*), count(DISTINCT final_episode_id) FROM read_parquet(?)",
            [str(corpus)],
        ).fetchone()
        if count != unique:
            raise IntegrityError("Duplicate episode identifiers in the corpus.")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--shard-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(f"Verified {check_shards(args.corpus, args.shard_dir)} episodes.")
    except IntegrityError as error:
        raise SystemExit(str(error)) from None
    except (OSError, KeyError, pa.ArrowException, duckdb.Error):
        raise SystemExit("Check Parquet readability, column types and available memory.") from None
