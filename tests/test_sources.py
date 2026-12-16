#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Check source files without connecting to BigQuery or installing the study runtime."""

import re
import sys
import unittest
from pathlib import Path

import sqlglot

# The message cleaner nests dozens of REGEXP_REPLACE calls.
sys.setrecursionlimit(8000)


def parse_sql(path):
    values = dict(
        PROJECT_ID="example", SOURCE_DATASET="source", WORK_DATASET="work",
        YEAR_START="2010", YEAR_END="2011",
    )
    query = re.sub(r"\$\{(\w+)\}", lambda m: values[m[1]], path.read_text())
    return sqlglot.parse(query, read="bigquery")


def pins(path):
    return dict(re.findall(r"^([\w.-]+)==(\S+)", path.read_text(), re.MULTILINE))


class Sources(unittest.TestCase):
    def test_bigquery_syntax(self):
        for folder in ("anchor", "heard", "analysis"):
            files = list(Path(folder).glob("*.sql"))
            self.assertTrue(files)
            for path in files:
                with self.subTest(path=path):
                    for statement in parse_sql(path):
                        self.assertNotIsInstance(statement, sqlglot.exp.Command)

    def test_direct_versions_match_locks(self):
        for folder in ("anchor", "heard", "analysis", "figures"):
            for path in Path(folder).glob("requirements*.txt"):
                if path.stem.endswith("-lock"):
                    continue
                with self.subTest(path=path):
                    direct = pins(path)
                    locked = pins(path.with_stem(path.stem + "-lock"))
                    self.assertTrue(direct)
                    self.assertLessEqual(direct.items(), locked.items())
