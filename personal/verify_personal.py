"""Minimalist 2-guardrail verifier for personal/cards (fixed header + verbatim quotes)."""

from pathlib import Path
import re

from core.verifier_base import CaseReport, CheckResult, normalize_ws, read_text_utf8

VALID_RATINGS = [
    "S-必存精读",
    "A-值得归档",
    "B-仅留索引",
    "Skip-水文跳过",
]

MIN_QUOTE_CHARS = 6
MIN_BODY_CHARS = 10

TITLE_RE = re.compile(r"^#\s+\S+", re.MULTILINE)
CONCLUSION_RE = re.compile(r"^\s*-\s*结论\s*[:：]\s*\S.+$", re.MULTILINE)
RATING_RE = re.compile(
    r"^\s*-\s*评级\s*[:：]\s*`?(S-必存精读|A-值得归档|B-仅留索引|Skip-水文跳过)`?\s*$",
    re.MULTILINE,
)
TAGS_LINE_RE = re.compile(r"^\s*-\s*标签\s*[:：]\s*(.+)$", re.MULTILINE)
TAG_ITEM_RE = re.compile(r"#\S+")
HR_RE = re.compile(r"^\s*---+\s*$", re.MULTILINE)


def _verify_single_card(card_path: Path, inbox_dir: Path) -> CaseReport:
    case_id = card_path.stem
    card_text = read_text_utf8(card_path)
    checks: list[CheckResult] = []

    # 1. 固定抬头与正文完整
    missing: list[str] = []
    if not TITLE_RE.search(card_text):
        missing.append("一级标题(# ...)")
    if not CONCLUSION_RE.search(card_text):
        missing.append("- 结论：...")
    if not RATING_RE.search(card_text):
        missing.append(f"- 评级：({' | '.join(VALID_RATINGS)})")

    tags_match = TAGS_LINE_RE.search(card_text)
    if not tags_match or not TAG_ITEM_RE.search(tags_match.group(1)):
        missing.append("- 标签：#...")

    hr_match = HR_RE.search(card_text)
    if not hr_match:
        missing.append("分割线(---)")
    else:
        body_after_hr = card_text[hr_match.end():]
        if len("".join(body_after_hr.split())) < MIN_BODY_CHARS:
            missing.append("分割线下方正文内容")

    checks.append(
        CheckResult(
            "固定抬头与正文完整",
            len(missing) == 0,
            "抬头完整且正文非空" if not missing else f"缺少或格式不符: {', '.join(missing)}",
        )
    )

    # 2. 原文引用防幻觉（按需核对：有 '>' 才核对原文）
    quotes: list[str] = []
    for line in card_text.splitlines():
        stripped = line.strip()
        if stripped.startswith(">"):
            q = stripped.lstrip(">").strip()
            if q:
                quotes.append(q)

    if not quotes:
        checks.append(CheckResult("原文引用防幻觉", True, "未使用原文引用（允许自由排版）"))
    else:
        source_path = inbox_dir / f"{case_id}.txt"
        if not source_path.exists():
            checks.append(CheckResult("原文引用防幻觉", False, f"找不到对应原文 {source_path.name}"))
        else:
            norm_source = normalize_ws(read_text_utf8(source_path))
            short_quotes = [q for q in quotes if len(q) < MIN_QUOTE_CHARS]
            bad_quotes = [q for q in quotes if len(q) >= MIN_QUOTE_CHARS and normalize_ws(q) not in norm_source]
            quote_ok = len(short_quotes) == 0 and len(bad_quotes) == 0
            if quote_ok:
                q_detail = f"全部 {len(quotes)} 条引文均在原文中精确匹配"
            elif short_quotes:
                q_detail = f"引文过短（需 >={MIN_QUOTE_CHARS} 字）: {short_quotes[0]}"
            else:
                q_detail = f"发现原文不存在的编造/改写引文: {bad_quotes[0][:30]}..."
            checks.append(CheckResult("原文引用防幻觉", quote_ok, q_detail))

    score = sum(1 for c in checks if c.passed)
    max_score = len(checks)
    return CaseReport(case_id=case_id, passed=(score == max_score), score=score, max_score=max_score, checks=checks)


def verify_personal(track_dir: Path) -> list[CaseReport]:
    """Verify all generated Markdown cards in personal/cards/."""
    cards_dir = track_dir / "cards"
    inbox_dir = track_dir / "inbox"
    if not cards_dir.exists():
        return []
    return [_verify_single_card(card_file, inbox_dir) for card_file in sorted(cards_dir.glob("*.md"))]
