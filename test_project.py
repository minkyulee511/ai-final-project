# -*- coding: utf-8 -*-
"""수면 기록 분석의 정제와 집계 테스트."""

import csv
from pathlib import Path
import tempfile
import unittest

import config
import main


class SleepRecordTests(unittest.TestCase):
    def setUp(self):
        self.settings = config.설정()

    def test_numeric_and_midnight_crossing_durations(self):
        rows = [
            {"날짜": "2026-03-03", "구분": "밤잠", "시간": "8"},
            {"날짜": "2026-03-04", "구분": "밤잠", "시간": "23:30~05:30"},
            {"날짜": "2026-03-05", "구분": "낮잠", "시간": "14:30~17:30"},
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual([row[2] for row in kept], [8, 6, 3])
        self.assertEqual(sum(discarded.values()), 0)

    def test_configured_maximum_is_inclusive(self):
        rows = [
            {"날짜": "2026-04-19", "구분": "낮잠", "시간": "24"},
            {"날짜": "2026-04-20", "구분": "낮잠", "시간": "24.1"},
            {"날짜": "2026-04-21", "구분": "낮잠", "시간": "-1"},
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual([row[2] for row in kept], [24])
        self.assertEqual(discarded["범위 밖"], 2)

    def test_invalid_and_empty_values_are_counted(self):
        rows = [
            {"날짜": "2026-03-03", "구분": "밤잠", "시간": ""},
            {"날짜": "2026-03-03", "구분": "밤잠", "시간": "충분히"},
            {"날짜": "2026-03-03", "구분": "밤잠", "시간": "25:00~26:00"},
            {"날짜": "2026-03-03", "구분": "밤잠", "시간": "08:00~08:00"},
            {"날짜": "2026-03-03", "구분": "밤잠", "시간": "08:00:30~09:00"},
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual(kept, [])
        self.assertEqual(discarded["수치가 비어 있음"], 1)
        self.assertEqual(discarded["숫자가 아님"], 1)
        self.assertEqual(discarded["시간 형식이 올바르지 않음"], 3)

    def test_invalid_date_and_category_are_discarded(self):
        rows = [
            {"날짜": "2026-02-30", "구분": "밤잠", "시간": "8"},
            {"날짜": "20260303", "구분": "밤잠", "시간": "8"},
            {"날짜": "2026-03-03", "구분": " ", "시간": "8"},
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual(kept, [])
        self.assertEqual(discarded["날짜가 올바르지 않음"], 2)
        self.assertEqual(discarded["분류가 비어 있음"], 1)

    def test_daily_and_category_aggregates(self):
        rows = [
            ("2026-03-03", "밤잠", 6.0),
            ("2026-03-03", "낮잠", 1.5),
            ("2026-03-04", "밤잠", 8.0),
        ]

        result = main.집계하기(rows)

        self.assertEqual(result["날짜별"], {"2026-03-03": 7.5, "2026-03-04": 8})
        self.assertEqual(result["분류별"]["밤잠"]["건수"], 2)
        self.assertEqual(result["분류별"]["밤잠"]["최댓값"], 8)
        self.assertEqual(result["일평균"], 7.75)
        self.assertEqual(result["전체평균"], 5.166666666666667)

    def test_csv_reader_handles_utf8_bom_and_required_columns(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "records.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.DictWriter(
                    file, fieldnames=["날짜", "구분", "시간"]
                )
                writer.writeheader()
                writer.writerow(
                    {"날짜": "2026-03-03", "구분": "밤잠", "시간": "8"}
                )

            rows = main.읽기(path, self.settings)

        self.assertEqual(rows[0]["시간"], "8")

    def test_missing_csv_columns_raise_clear_error(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "records.csv"
            path.write_text("날짜,시간\n2026-03-03,8\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "필요한 열"):
                main.읽기(path, self.settings)

    def test_graph_scales_to_daily_total_above_eight_hours(self):
        class FakeCanvas:
            def __init__(self):
                self.rectangles = []

            def delete(self, tag):
                pass

            def winfo_width(self):
                return 800

            def winfo_height(self):
                return 280

            def create_line(self, *args, **kwargs):
                pass

            def create_text(self, *args, **kwargs):
                pass

            def create_rectangle(self, *args, **kwargs):
                self.rectangles.append(args)

        canvas = FakeCanvas()
        main._그래프_그리기(canvas, {"2026-03-03": 12})

        self.assertEqual(len(canvas.rectangles), 1)
        self.assertGreaterEqual(canvas.rectangles[0][1], 30)


if __name__ == "__main__":
    unittest.main()
