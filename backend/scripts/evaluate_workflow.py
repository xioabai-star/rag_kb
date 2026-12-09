"""运行报销与地图的 20 个验收场景。可用 --output 保存实际结果。"""
import argparse
import json
import os
import platform
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

LIFECYCLE = "test_reimbursement_lifecycle.ReimbursementLifecycleTest"
POLICY = "test_reimbursement_policy.ReimbursementPolicyTest"
MAP = "test_amap_workflow.MapWorkflowTest"

SCENARIOS = [
    ("信息收集", "完整输入", "test_reimbursement_info.ReimbursementInfoTest", "recognizes_complete_info"),
    ("信息收集", "多轮补参", "test_reimbursement_collection_node.ReimbursementCollectionNodeTest", "keeps_city_when_collecting_nightly_amounts"),
    ("信息收集", "修改草稿", LIFECYCLE, "edit_rechecks_rules_and_reopen_recovers_receipt"),
    ("制度", "符合标准", POLICY, "check_lodging_expense"),
    ("制度", "逐晚核对超标", POLICY, "excess_is_calculated_per_night"),
    ("制度", "缺少制度出处", LIFECYCLE, "missing_policy_evidence_blocks_confirmation"),
    ("确认与归属", "正常确认", LIFECYCLE, "confirm_writes_formal_claim"),
    ("确认与归属", "取消草稿", LIFECYCLE, "cancel_blocks_submissions_and_preserves_ownership"),
    ("确认与归属", "过期版本", LIFECYCLE, "expired_revision"),
    ("确认与归属", "他人访问", LIFECYCLE, "foreign_confirmation"),
    ("可靠性", "顺序重试", LIFECYCLE, "sequential_retry"),
    ("可靠性", "跨连接并发确认", LIFECYCLE, "concurrent_confirmations"),
    ("可靠性", "同键异版本", LIFECYCLE, "key_bound_to_request"),
    ("可靠性", "提交后丢失回执", LIFECYCLE, "lost_receipt_after_commit"),
    ("可靠性", "待确认时重开连接", LIFECYCLE, "pending_after_reopen"),
    ("可靠性", "取消后确认", LIFECYCLE, "cancel_then_confirm"),
    ("MCP", "天气与连接复用", MAP, "weather_reuses_connection"),
    ("MCP", "两次地理编码与公交", MAP, "route_uses_both_geocodes"),
    ("MCP", "缺少或查不到地名", MAP, "missing_or_unknown_address"),
    ("MCP", "超时重试与恢复", MAP, "timeout_then_reconnect"),
]


def main():
    os.environ.setdefault("DEEPSEEK_API_KEY", "offline-acceptance")
    for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        os.environ[name] = "false"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = []
    for group, title, cls, method in SCENARIOS:
        name = f"tests.{cls}.test_{method}"
        suite = unittest.defaultTestLoader.loadTestsFromName(name)
        result = unittest.TextTestRunner(verbosity=0).run(suite)
        cases.append(dict(group=group, title=title, test=name,
                          passed=result.wasSuccessful() and result.testsRun == 1 and not result.skipped))
    report = dict(python=platform.python_version(), platform=platform.system(),
                  passed=sum(case["passed"] for case in cases), total=len(cases), cases=cases)
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
