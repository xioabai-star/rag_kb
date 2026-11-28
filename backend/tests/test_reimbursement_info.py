import unittest

from app.services.reimbursement.info import collect_reimbursement_info


class ReimbursementInfoTest(unittest.TestCase):
    def test_keeps_city_when_adding_nightly_amounts(self):
        result = collect_reimbursement_info(
            current_info={"city": "上海"},
            new_info={"nightly_amount_fen": [49000, 49000]},
        )

        self.assertEqual(result["info"]["city"], "上海")
        self.assertEqual(
            result["info"]["nightly_amount_fen"],
            [49000, 49000],
        )

    def test_reports_missing_dates_and_reason(self):
        result = collect_reimbursement_info(
            current_info={"city": "上海"},
            new_info={"nightly_amount_fen": [49000, 49000]},
        )

        self.assertCountEqual(
            result["missing_fields"],
            ["check_in_date", "check_out_date", "reason"],
        )

    def test_reports_empty_fields_as_missing(self):
        result = collect_reimbursement_info(
            current_info={
                "city": "上海",
                "nightly_amount_fen": [49000, 49000],
            },
            new_info={
                "check_in_date": "",
                "check_out_date": None,
                "reason": "",
            },
        )

        self.assertCountEqual(
            result["missing_fields"],
            ["check_in_date", "check_out_date", "reason"],
        )

    def test_keeps_city_when_new_city_is_none(self):
        result = collect_reimbursement_info(
            current_info={"city": "上海"},
            new_info={
                "city": None,
                "nightly_amount_fen": [49000, 49000],
            },
        )

        self.assertEqual(result["info"]["city"], "上海")

    def test_recognizes_complete_info(self):
        result = collect_reimbursement_info(
            current_info={
                "city": "上海",
                "nightly_amount_fen": [49000, 49000],
            },
            new_info={
                "check_in_date": "2026-12-01",
                "check_out_date": "2026-12-03",
                "reason": "客户拜访",
            },
        )

        self.assertEqual(result["missing_fields"], [])
