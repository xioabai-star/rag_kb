import unittest
from unittest.mock import AsyncMock, patch

from langchain_core.messages import HumanMessage

from app.schemas.reimbursement import ReimbursementInfoParams
from app.services.rag.nodes import collect_reimbursement_info_node


class ReimbursementCollectionNodeTest(unittest.IsolatedAsyncioTestCase):
    async def test_keeps_city_when_collecting_nightly_amounts(self):
        state = {
            "messages": [
                HumanMessage(content="两晚住宿费，每晚490元"),
            ],
            "reimbursement_info": {"city": "上海"},
        }

        extracted = ReimbursementInfoParams(
            nightly_amounts_yuan=["490", "490"],
        )

        with patch("app.services.rag.nodes.llm") as mock_llm:
            mock_llm.with_structured_output.return_value.ainvoke = AsyncMock(
                return_value=extracted,
            )
            result = await collect_reimbursement_info_node(state)

        self.assertEqual(result["reimbursement_info"]["city"], "上海")
        self.assertEqual(
            result["reimbursement_info"]["nightly_amount_fen"],
            [49000, 49000],
        )
        self.assertCountEqual(
            result["reimbursement_missing_fields"],
            ["check_in_date", "check_out_date", "reason"],
        )