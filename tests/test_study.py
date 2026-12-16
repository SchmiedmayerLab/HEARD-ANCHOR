#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Exercise the study's SQL expressions and file contracts without clinical data."""

import csv
import tempfile
import unittest
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlglot import exp

from studies.ckm.check_shards import check_shards
from test_sources import parse_sql


def expression(path, alias):
    statement, = parse_sql(Path(path))
    result, = [item.this for item in statement.find_all(exp.Alias) if item.alias == alias]
    return result.sql("duckdb")


class Study(unittest.TestCase):
    def test_annual_stage_precedence(self):
        case = expression("anchor/23_cohort_ckm_staged_by_year.sql", "ckm_stage")
        stages = duckdb.sql(f"""
            SELECT {case} FROM (SELECT *, 0 AS ckd_very_high FROM (VALUES
                (1, 1, 1, 0, 1, 1), (2, 0, 1, 0, 1, 1), (3, 0, 0, 0, 1, 1),
                (4, 0, 0, 1, 1, 1), (5, 0, 0, 1, 0, 1), (6, 0, 0, 1, 0, 0)
            ) inputs(seq, clinical_cvd, kidney_failure, has_codable_data, s2_any, s1_any)) b,
            (SELECT NULL AS prehf_pos_year) ph, (SELECT NULL AS prevent_ge20) pv,
            (SELECT NULL AS cac_ge100_year) cac, (SELECT NULL AS abi_low_year) abi ORDER BY b.seq
        """).fetchall()
        self.assertEqual([s for s, in stages],
                         ["Stage_4", "Stage_3", "UNCODABLE", "Stage_2", "Stage_1", "Stage_0"])

    def test_episode_thresholds(self):
        case = expression("heard/03_episode_thread_map.sql", "is_new_episode")
        for direction, minutes, expected in [(1, 15, 0), (1, 16, 1), (2, 168 * 60, 0), (2, 169 * 60, 1)]:
            with self.subTest(direction=direction, minutes=minutes):
                actual, = duckdb.execute(f"""
                    SELECT {case} FROM (SELECT 1 AS prev_last_dir, ? AS first_dir,
                        TIMESTAMP '2000-01-01' AS prev_thread_end,
                        prev_thread_end + ? * INTERVAL '1 minute' AS thread_start)
                """, [direction, minutes]).fetchone()
                self.assertEqual(actual, expected)

    def test_cluster_denominator(self):
        with Path("analysis/cluster_families.csv").open() as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), 115)
        self.assertEqual(len({row["cluster"] for row in rows}), 115)
        self.assertEqual(len({row["family"] for row in rows}), 13)
        self.assertEqual(sum(int(row["n_questions"]) for row in rows), 12_335_676)


class Shards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.corpus = self.folder / "corpus.parquet"
        self.first = self.folder / "shard_0000.parquet"
        self.second = self.folder / "shard_0001.parquet"
        self.rows = pa.table({"final_episode_id": ["a", "b"], "pat_map_id": ["p", "p"],
                              "both_direction": [1, 0]})
        pq.write_table(self.rows, self.corpus, row_group_size=1)
        pq.write_table(self.rows.slice(0, 1), self.first)
        pq.write_table(self.rows.slice(1), self.second)

    def test_complete(self):
        self.assertEqual(check_shards(self.corpus, self.folder), 2)

    def test_missing_and_extra(self):
        self.second.rename(self.folder / "shard_0002.parquet")
        with self.assertRaisesRegex(ValueError, "shard set"):
            check_shards(self.corpus, self.folder)

    def test_stale(self):
        pq.write_table(self.rows.slice(0, 1), self.second)
        with self.assertRaisesRegex(ValueError, "Shard 1"):
            check_shards(self.corpus, self.folder)

    def test_duplicate_across_groups(self):
        row = self.rows.slice(0, 1)
        pq.write_table(pa.concat_tables([row, row]), self.corpus, row_group_size=1)
        pq.write_table(row, self.second)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            check_shards(self.corpus, self.folder)
