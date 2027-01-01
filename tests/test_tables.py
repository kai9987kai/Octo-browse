"""No Qt, website or data files needed to check table identity, storage or alignment."""

import json
import tempfile
import unittest
from pathlib import Path

from octobrowse.post_lesson import cargo, rates
from octobrowse.table_files import delimited, pack, read, unpack, validate
from octobrowse.table_match import (
    CHANGED, EMPTY, EQUAL, LEFT, MATCHED, REPEATED, REVIEW, RIGHT, SAME, align, common, suggestions,
)
from octobrowse.tables import MAX_PACK, Cell, Table


class GridTests(unittest.TestCase):
    def test_hierarchical_header_and_original_slots(self):
        a, _ = cargo()
        self.assertEqual(a.headings, ("Pier", "Shift", "Mail / Mass", "Mail / Bags"))
        self.assertEqual(a.rows[1], ("North", "Dusk", "800 g", "3"))
        self.assertEqual(a.position(1, 0), (2, 0))
        self.assertEqual(a.position(1, 2), (3, 1))
        self.assertEqual(a.address(1, 2), "row 4, cell 2")
        self.assertEqual(a.cell(1, 0).down, 2)
        for index in ((-1, 0), (4, 1), (1, -1), (1, 4)):
            with self.assertRaises(ValueError):
                a.position(*index)

    def test_no_header_and_repeated_header_preserve_distinct_coordinates(self):
        t = Table.flat([["A", "A"], ["x", "y"]], 0)
        self.assertEqual(t.headings, ("Column 1", "Column 2"))
        self.assertEqual(t.rows[0], ("A", "A"))
        a = Table.flat([["x", "x"], ["x", "x"], ["3", "3"]], 2)
        self.assertEqual(a.headings, ("x / x", "x / x"))
        self.assertFalse(common(a, a))
        self.assertNotEqual(t.fingerprint, Table.flat(t.rows).fingerprint)

    def test_same_values_different_merge_addresses_different_hashes(self):
        a = Table("", 0, ((Cell("🌕", 1, 2),),))
        b = Table.flat([["🌕", "🌕"]], 0)
        self.assertEqual(a.rows, b.rows)
        self.assertNotEqual(a.fingerprint, b.fingerprint)
        self.assertNotIn("🌕", repr(a))
        self.assertNotIn("🌕", repr(a.cells[0][0]))

    def test_span_overlap_hole_and_header_crossing_rejected(self):
        for data, headers in (
            (((Cell("A"), Cell("B", 2)), (Cell("overlap", 1, 2),)), 0),
            (((Cell("head", 2),), ()), 1),
            (((Cell("too high", 2),),), 0),
            (((Cell("first"), Cell("second")), (Cell("short"),)), 0),
            (((Cell("wide", 1, 32), Cell("overflow")),), 0),
            (((Cell("cap", 512, 32),),) + ((),) * 511, 0),
            (((Cell("z" * 512, 256),),) + ((),) * 255, 0),
            (((),), 0), ((("bad",),), 0),
        ):
            with self.subTest(headers=headers), self.assertRaises(ValueError):
                Table("", headers, data)

    def test_bounds_and_wrong_types(self):
        for values in (["x", 0, 1], ["x", 4.0, 1], ["x", True, 1], ["x", 1, False],
                       ["x", 1, 33], ["x", 513, 1], [123], [" " * 513]):
            with self.assertRaises(ValueError):
                Cell(*values)
        for rows, header in (([], 0), (["123"], 0), ([["a"]], 1), ([["a"]] * 513, 1), ([[""]] * 6, 6),
                             ([["a"]], False), ([[""] * 33], 0)):
            with self.assertRaises(ValueError):
                Table.flat(rows, header)
        self.assertEqual(len(Table.flat([["a"]] * 512, 1).rows), 511)

    def test_plain_fields_only(self):
        self.assertEqual(Cell("  Été\n \t港\u00a0").text, "Été 港")
        for text in ("password", "token\u202ecolumn", "API Key", "Card number", "access_token",
                     "\0", "\ud800", "credit card", "4111 1111 1111 1111", "Bearer abcdefghi"):
            with self.assertRaises(ValueError):
                Cell(text)
            with self.assertRaises(ValueError):
                Table.flat([["x"]], 0, caption=text)


class PortableTables(unittest.TestCase):
    def test_exact_rebuild_and_silent_origin_omission(self):
        for table in (*rates(), *cargo()):
            data = pack(table).encode()
            self.assertEqual(unpack(data), table)
            self.assertEqual(pack(unpack(data)).encode(), data)
            self.assertEqual(set(json.loads(data)), {"format", "sha256", "table"})
            self.assertNotIn(b"post.example", data)

    def test_damaged_bounded_or_forged_file(self):
        data = pack(cargo()[0]).encode()
        for payload in (b"", data[:-1], b"\xff", b"{" * 2000, b"[" * 3000, data + b"\n",
                        data.replace(b"North", b"South"), data.replace(b"Table 1", b"Table 2"),
                        data.replace(b'{"format"', b'{"format":0,"format"'), b" " * (MAX_PACK + 1),
                        data.replace(b'"cells"', b'"h"'), data.replace(b'"Dusk",1', b'"Dusk",true')):
            with self.assertRaises(ValueError):
                unpack(payload)

    def test_data_shape(self):
        obj = rates()[0].payload()
        for bad in (None, [{"headers": 1}], obj | {"junk": "oops"}, obj | {"cells": [{}]},
                    obj | {"cells": [[None]]}, obj | {"cells": [[["x"]]]}):
            with self.assertRaises(ValueError):
                Table.decode(bad)

    def test_delimiters_unicode_quotes_and_embedded_newlines(self):
        text = '\ufeffCity,"Total, all"\r\n\r\n"O""Hare",34\r\n"North\nPier",10'
        table = delimited(text.encode(), ",")
        self.assertEqual(table.headings, ("City", "Total, all"))
        self.assertEqual(table.rows, (('O"Hare', "34"), ("North Pier", "10")))
        self.assertEqual(delimited(b"a\tb\nc\td", "\t", header=False).rows[0], ("a", "b"))

    def test_no_loose_or_unbounded_csv(self):
        for bad in (b"", b"a\nb,c", b"x\n\xff", b'x\n"broken', b"x\n" * 513,
                    b"x," * 128_193, b"a\n" + b"x" * 150_000):
            with self.assertRaises(ValueError):
                delimited(bad, ",")
        for sep in (";", "abc", ""):
            with self.assertRaises(ValueError):
                delimited(b"a\nb", sep)

    def test_file_round_trip_no_html_read_no_redirect(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            source = root / "Été 港.octotable"
            validate(source, existing=False)
            source.write_bytes(pack(rates()[0]).encode())
            self.assertEqual(read(source), rates()[0])
            for bad in (root, root / "file.html", root / "page.octopages", root / "not-here.csv"):
                with self.assertRaises(ValueError):
                    read(bad)
            for suffix, sep in ((".CSV", ","), (".tsv", "\t")):
                file = source.with_suffix(suffix)
                file.write_bytes(f"City{sep}Count\nA{sep}1".encode())
                self.assertEqual(read(file).rows, (("A", "1"),))
                with self.assertRaises(ValueError):
                    validate(file, existing=False)
            file.write_bytes(b"x" * (MAX_PACK + 1))
            with self.assertRaises(ValueError):
                read(file)


class Matching(unittest.TestCase):
    def test_reordering_and_equivalent_durations(self):
        a, b = rates()
        self.assertEqual(common(a, b), ((0, 0), (1, 3), (2, 1), (3, 2)))
        rows = align(a, b, ((0, 0),))
        self.assertEqual([(row.a, row.b) for row in rows.links], [(0, 1), (1, 0)])
        town, island = rows.values((3, 2))
        self.assertEqual((town.state, island.state), (CHANGED, EQUAL))
        self.assertEqual(town.delta.display(difference=True), "−5 min")
        self.assertEqual(island.delta.amount, 0)

    def test_missing_and_duplicate_never_steal_a_counterpart(self):
        a = Table.flat([["Key", "Info"], ["", "a"], ["x", "a"], ["x", "b"], ["y", "z"]])
        b = Table.flat([["Key", "Info"], ["x", "b"], ["X", "c"], ["", "v"], ["z", "v"]])
        rows = align(a, b, ((0, 0),))
        self.assertEqual(rows.counts, {EMPTY: 2, REPEATED: 3, LEFT: 1, RIGHT: 2})
        self.assertEqual(rows.links[1].counts, (2, 1))
        self.assertEqual(len(rows.values((1, 1))), 8)
        self.assertTrue(all((link.a is None) != (link.b is None) for link in rows.links))
        self.assertEqual(rows.links[0].label, "(blank)")

    def test_case_unicode_and_tuple_boundaries(self):
        table = Table.flat([["a", "b", "c"], ["港", "É", "10"], ["港", "E\u0301", "7"],
                            ["x", "y·z", "8"], ["x·y", "z", "7"]])
        rows = align(table, table, ((0, 0), (1, 1)))
        self.assertEqual(rows.counts, {MATCHED: 4})
        self.assertEqual([c.state for c in rows.values((2, 2))], [SAME] * 4)

    def test_reserved_markers_and_separator_in_key_labels_are_reversible(self):
        from octobrowse.table_match import key_label

        keys = (("", "b"), ("(blank)", "b"), ("a · b", "c"), ("a", "b · c"),
                ('["(blank)", "b"]',), ("港 · 島", "2"))
        labels = [key_label(k) for k in keys]
        self.assertEqual(len(set(labels)), len(keys))
        self.assertEqual(labels[0], "(blank) · b")
        for label, key in zip(labels[1:], keys[1:], strict=True):
            self.assertEqual(tuple(json.loads(label)), key)

    def test_compound_key_repairs_only_appropriate_matches(self):
        a, b = cargo()
        self.assertEqual(align(a, b, ((0, 0),)).counts, {REPEATED: 4, MATCHED: 1, LEFT: 1, RIGHT: 1})
        tip = suggestions(a, b)[0]
        self.assertEqual((tip.columns, tip.paired, tip.unresolved), (((0, 0), (1, 1)), 3, 0))
        self.assertEqual(align(a, b, tip.columns).counts, {MATCHED: 3, LEFT: 1, RIGHT: 1})
        self.assertFalse(suggestions(a, Table.flat([["x"]], 0)))

    def test_distinct_units_and_literal_wording(self):
        def t(v):
            return Table.flat([["A", "B"], ["Q", v]])

        for a, b, expected in (("A", "B", CHANGED), ("", "", SAME), ("1 kg", "1 L", REVIEW),
                               ("1 GB", "bad", REVIEW), ("1.0", "1", EQUAL)):
            self.assertEqual(align(t(a), t(b), ((0, 0),)).values((1, 1))[0].state, expected)

    def test_invalid_keys_and_value_columns(self):
        a, b = cargo()
        for keys in ((), ((1, 1),) * 4, ((0, 1), (0, 2)), ((1, 1), (2, 1)), ((0, -1),),
                     ((True, 1),), ((0, 4),), ((2,),)):
            with self.assertRaises(ValueError):
                align(a, b, keys)
        with self.assertRaises(ValueError):
            align(a, b, ((0, 1),)).values((2, 1))
