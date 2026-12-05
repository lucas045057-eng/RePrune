"""Shared data models, file helpers, and terminal reporting for verifiers."""

from dataclasses import dataclass
import hashlib
from pathlib import Path


@dataclass
class CheckResult:
    """Result of a single deterministic verification check."""

    name: str
    passed: bool
    detail: str


@dataclass
class CaseReport:
    """Aggregated verification report for one card or artifact."""

    case_id: str
    passed: bool
    score: int
    max_score: int
    checks: list[CheckResult]


def read_text_utf8(path: Path) -> str:
    """Read a UTF-8 text file (stripping optional BOM)."""
    return path.read_text(encoding="utf-8-sig")


def write_text_utf8(path: Path, content: str) -> None:
    """Write a UTF-8 text file, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def sha256_file(path: Path) -> str:
    """Return the lowercase SHA-256 hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_ws(text: str) -> str:
    """Collapse all whitespace to compare quotes reliably across line wraps."""
    return "".join(text.split())


def print_report(title: str, reports: list[CaseReport]) -> None:
    """Print a clean Chinese verification report."""
    print(f"\n=== [{title}] 验证报告 ===")
    if not reports:
        print("未找到可验证的输出文件。")
        return

    passed_count = 0
    total_score = 0
    total_max = 0

    for report in reports:
        status = "PASS" if report.passed else "FAIL"
        if report.passed:
            passed_count += 1
        total_score += report.score
        total_max += report.max_score
        print(f"- {report.case_id}: [{status}] ({report.score}/{report.max_score})")
        for chk in report.checks:
            if not chk.passed:
                print(f"    x {chk.name}: {chk.detail}")

    pass_rate = (passed_count / len(reports)) * 100.0
    score_pct = (total_score / total_max) * 100.0 if total_max else 0.0
    print(
        f"汇总: {passed_count}/{len(reports)} 通过 ({pass_rate:.1f}%), "
        f"总得分 {total_score}/{total_max} ({score_pct:.1f}%)"
    )
