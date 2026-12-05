"""Minimalist CLI for the personal knowledge base Intent + RSI lab."""

import argparse
from pathlib import Path
import sys

from core.api_runner_stub import run_batch
from core.critic_runner import run_critic
from core.evolution import (
    MAX_SKILL_RULES,
    count_skill_rules,
    load_latest_meta,
    record_snapshot,
    rollback_snapshot,
    verify_skills,
)
from core.verifier_base import print_report, read_text_utf8, sha256_file
from personal.verify_personal import verify_personal

ROOT_DIR = Path(__file__).resolve().parent
PERSONAL_DIR = ROOT_DIR / "personal"


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")


def _run_verify(strict: bool) -> int:
    card_reports = verify_personal(PERSONAL_DIR)
    skills_report = verify_skills(PERSONAL_DIR)
    print_report("个人知识卡片验收", card_reports)
    print_report("经验手册护栏检查", [skills_report])

    cards_ok = bool(card_reports) and all(r.passed for r in card_reports)
    all_ok = cards_ok and skills_report.passed
    if strict and not all_ok:
        return 1
    return 0


def _run_status() -> int:
    intent_hash = sha256_file(PERSONAL_DIR / "intent.md")[:12]
    rule_count = count_skill_rules(read_text_utf8(PERSONAL_DIR / "skills.md"))
    inbox_count = len(list((PERSONAL_DIR / "inbox").glob("*.txt")))
    card_count = len(list((PERSONAL_DIR / "cards").glob("*.md")))
    latest = load_latest_meta(PERSONAL_DIR)
    latest_str = (
        f"{latest['version']} ({latest['passed_cases']}/{latest['total_cases']} 通过, {latest['pass_rate']}%)"
        if latest
        else "尚无快照"
    )

    print("\n=== 个人知识库（Intent + RSI 极简实验台） ===")
    print(f"  intent.md 指纹 : {intent_hash}")
    print(f"  skills.md 规则数: {rule_count}/{MAX_SKILL_RULES}")
    print(f"  原始资料 / 卡片 : {inbox_count} 份原始资料 / {card_count} 张卡片")
    print(f"  最新演化快照    : {latest_str}")
    return 0


def main() -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="Personal Knowledge Base Intent + RSI Lab")
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", help="检查卡片质量与 skills.md 硬护栏")
    p_verify.add_argument("--strict", action="store_true", help="有 FAIL 时返回非零退出码")

    p_snap = sub.add_parser("snapshot", help="校验护栏与退化后保存 skills.md 快照")
    p_snap.add_argument("--note", required=True, help="本轮演化修改说明")
    p_snap.add_argument("--allow-regression", action="store_true", help="允许在旧题退化时强制存档")

    p_rb = sub.add_parser("rollback", help="将 skills.md 回滚到指定历史快照")
    p_rb.add_argument("--to", required=True, help="目标版本号，例如 v000")
    p_rb.add_argument("--dry-run", action="store_true", help="仅预览，不覆盖文件")

    sub.add_parser("status", help="查看当前家规指纹、规则数与最新快照状态")
    sub.add_parser("run-batch", help="可选：配置环境变量后调用大模型批量整理 inbox/")

    p_critic = sub.add_parser("critic", help="可选第 2 层：用毒舌编辑 4 题是非清单审阅卡片")
    p_critic.add_argument("--case", default=None, help="指定单个卡片名（不带 .md），不填则审阅全部")

    args = parser.parse_args()

    if args.command == "verify":
        return _run_verify(args.strict)
    if args.command == "status":
        return _run_status()
    if args.command == "snapshot":
        card_reports = verify_personal(PERSONAL_DIR)
        skills_report = verify_skills(PERSONAL_DIR)
        print_report("个人知识卡片验收", card_reports)
        print_report("经验手册护栏检查", [skills_report])
        saved = record_snapshot(
            PERSONAL_DIR,
            card_reports,
            skills_report,
            args.note,
            allow_regression=args.allow_regression,
        )
        return 0 if saved else 1
    if args.command == "rollback":
        rollback_snapshot(PERSONAL_DIR, args.to, dry_run=args.dry_run)
        return 0
    if args.command == "run-batch":
        return run_batch(PERSONAL_DIR)
    if args.command == "critic":
        return run_critic(PERSONAL_DIR, case_id=args.case)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
