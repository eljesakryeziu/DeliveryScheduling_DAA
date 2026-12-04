import copy
import json
from decimal import Decimal
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fixed_optimizer import solve_fixed
from validate_schedule import load_json, validate_schedule


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.data = {"1": {"1": [[2, 1, 2, 3]]}, "2": {"2": [[3, 4, 5, 6]]}}
        self.windows = [
            {"station_id": 1, "start": 2, "end": 2},
            {"station_id": 2, "start": 3, "end": 3},
        ]
        self.schedule = solve_fixed(self.data, self.windows, "greedy")
        self.schedule = json.loads(json.dumps(self.schedule), parse_float=Decimal)

    def test_exact_gap_and_score(self):
        self.assertEqual(validate_schedule(self.data, self.schedule)[:4], (2, 2, 2, 1))

    def test_fixed_count_and_score_models(self):
        for method in ("count", "score"):
            with self.subTest(method=method):
                result = solve_fixed(self.data, self.windows, method, seconds=2)
                self.assertEqual(result["solver_status"], "OPTIMAL")
                self.assertEqual(result["score"], 1)
                self.assertEqual(result["delivery_count"], 2)

    def test_rejects_lie_in_score(self):
        self.schedule["score"] = 2
        with self.assertRaisesRegex(ValueError, "Pikët"):
            validate_schedule(self.data, self.schedule)

    def test_rejects_duplicate(self):
        self.schedule["deliveries"].append(copy.deepcopy(self.schedule["deliveries"][0]))
        with self.assertRaisesRegex(ValueError, "dy herë"):
            validate_schedule(self.data, self.schedule)

    def test_rejects_invalid_index(self):
        self.schedule["deliveries"][0]["opportunity_index"] = 10
        with self.assertRaisesRegex(ValueError, "Indeks"):
            validate_schedule(self.data, self.schedule)

    def test_rejects_arrival_outside_window(self):
        self.schedule["station_windows"][0].update(start=1, end=1)
        with self.assertRaisesRegex(ValueError, "jashtë dritares"):
            validate_schedule(self.data, self.schedule)

    def test_rejects_short_gap(self):
        self.schedule["station_windows"][0]["end"] = 3
        with self.assertRaisesRegex(ValueError, "më pak se një ditë"):
            validate_schedule(self.data, self.schedule)
        validate_schedule(self.data, self.schedule, allow_overlap=True)

    def test_archived_main_result(self):
        data = load_json(ROOT / "data" / "spoc" / "scheduling" / "candidates.txt")
        result = load_json(ROOT / "schedule_esa_score_fixed_windows.json")
        count, served, _, score, _, _ = validate_schedule(data, result)
        self.assertEqual((count, served, str(score)), (319, 12, "6.085146"))

