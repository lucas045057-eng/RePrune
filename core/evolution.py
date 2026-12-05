"""Skills guardrails, snapshot versioning, regression gating, and rollback."""

from datetime import datetime
import json
from pathlib import Path
import re

from core.verifier_base import CaseReport, CheckResult, read_text_utf8, sha256_file, write_text_utf8

MAX_SKILL_RULES = 15
MAX_RULE_CHARS = 150
MAX_SKILLS_TOTAL_CHARS = 2500
MAX_NEW_RULES_PER_ROUND = 3

BULLET_LINE_RE = re.compile(r"^\s*(?:[-*]|\d+\.)\s+(.+)$")
RULE_ID_RE = re.compile(r"^\[(?P<id>S-\d{2,3})\]\s+(?P<body>.+)$")
SNAPSHOT_FILE_RE = re.compile(r"^skills_v(\d{3})\.md$")

LOG_HEADER = (
    "# 个人知识库演化日志（Evolution Log）\n\n"
    "| 版本 | 时间 | intent指纹 | 规则数 | 通过率 | 平均得分 | 退化检查 | 修改说明 |\n"
    "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
)


def extract_skill_rules(skills_text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Parse numbered rules under '## 规则区' or '## 已沉淀规则'."""
    in_rules_section = False
    parsed: list[tuple[str, str]] = []
    malformed: list[str] = []

    for line in skills_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            in_rules_section = ("规则区" in stripped) or ("已沉淀规则" in stripped)
            continue
        if not in_rules_section:
            continue
        bullet_match = BULLET_LINE_RE.match(line)
        if not bullet_match:
            continue
        content = bullet_match.group(1).strip()
        id_match = RULE_ID_RE.match(content)
        if id_match:
            parsed.append((id_match.group("id"), id_match.group("body").strip()))
        else:
            malformed.append(stripped)

    return parsed, malformed


def count_skill_rules(skills_text: str) -> int:
    """Count total rule bullets under the rules section."""
    parsed, malformed = extract_skill_rules(skills_text)
    return len(parsed) + len(malformed)


def list_snapshot_versions(track_dir: Path) -> list[str]:
    """Return sorted snapshot version strings (e.g. ['v000', 'v001'])."""
    snapshots_dir = track_dir / "snapshots"
    if not snapshots_dir.exists():
        return []
    versions: list[str] = []
    for item in snapshots_dir.iterdir():
        match = SNAPSHOT_FILE_RE.match(item.name)
        if match:
            versions.append(f"v{match.group(1)}")
    return sorted(versions)


def load_latest_meta(track_dir: Path) -> dict | None:
    """Load metadata JSON for the latest snapshot if any exists."""
    versions = list_snapshot_versions(track_dir)
    if not versions:
        return None
    latest = versions[-1]
    meta_path = track_dir / "snapshots" / f"meta_{latest}.json"
    if not meta_path.exists():
        return None
    return json.loads(read_text_utf8(meta_path))


def verify_skills(track_dir: Path) -> CaseReport:
    """Enforce deterministic guardrails on personal/skills.md."""
    skills_path = track_dir / "skills.md"
    if not skills_path.exists():
        chk = CheckResult("规则文件存在", False, f"缺少 {skills_path.name}")
        return CaseReport("skills.md", False, 0, 1, [chk])

    skills_text = read_text_utf8(skills_path)
    parsed, malformed = extract_skill_rules(skills_text)
    total_count = len(parsed) + len(malformed)
    checks: list[CheckResult] = []

    # 1. 条数上限
    checks.append(
        CheckResult(
            "规则条数上限",
            total_count <= MAX_SKILL_RULES,
            f"当前 {total_count}/{MAX_SKILL_RULES} 条"
            if total_count <= MAX_SKILL_RULES
            else f"当前 {total_count} 条，超过上限 {MAX_SKILL_RULES} 条（请先合并或淘汰旧规则）",
        )
    )

    # 2. 编号格式与唯一性
    seen_ids: set[str] = set()
    dup_ids: list[str] = []
    for rid, _ in parsed:
        if rid in seen_ids:
            dup_ids.append(rid)
        seen_ids.add(rid)
    format_ok = len(malformed) == 0 and len(dup_ids) == 0
    if format_ok:
        fmt_detail = f"{len(parsed)} 条规则编号唯一且格式合规"
    else:
        parts: list[str] = []
        if malformed:
            parts.append(f"缺少 [S-NN] 编号: {malformed[0][:30]}")
        if dup_ids:
            parts.append(f"重复编号: {', '.join(dup_ids)}")
        fmt_detail = "；".join(parts)
    checks.append(CheckResult("编号格式与唯一性", format_ok, fmt_detail))

    # 3. 篇幅精简控制
    long_rules = [f"{rid}({len(body)}字)" for rid, body in parsed if len(body) > MAX_RULE_CHARS]
    total_chars = len(skills_text.strip())
    len_ok = len(long_rules) == 0 and total_chars <= MAX_SKILLS_TOTAL_CHARS
    if len_ok:
        len_detail = f"单条均 <={MAX_RULE_CHARS} 字，全文 {total_chars}/{MAX_SKILLS_TOTAL_CHARS} 字"
    else:
        issues: list[str] = []
        if long_rules:
            issues.append(f"单条超长: {', '.join(long_rules)} (上限 {MAX_RULE_CHARS} 字)")
        if total_chars > MAX_SKILLS_TOTAL_CHARS:
            issues.append(f"全文超长: {total_chars}/{MAX_SKILLS_TOTAL_CHARS} 字")
        len_detail = "；".join(issues)
    checks.append(CheckResult("篇幅精简控制", len_ok, len_detail))

    # 4. 禁止死背考题名
    inbox_dir = track_dir / "inbox"
    leaked_stems: list[str] = []
    if inbox_dir.exists():
        for src in sorted(inbox_dir.glob("*.txt")):
            if src.stem and src.stem in skills_text:
                leaked_stems.append(src.stem)
    checks.append(
        CheckResult(
            "禁止死背考题名",
            len(leaked_stems) == 0,
            "未出现具体样例文件名，保持通用规律"
            if not leaked_stems
            else f"规则中禁止出现具体样例名: {', '.join(leaked_stems)}",
        )
    )

    # 5. 防整篇重写（增量护栏）
    versions = list_snapshot_versions(track_dir)
    if versions:
        prev_ver = versions[-1]
        prev_text = read_text_utf8(track_dir / "snapshots" / f"skills_{prev_ver}.md")
        prev_parsed, _ = extract_skill_rules(prev_text)
        prev_ids = {rid for rid, _ in prev_parsed}
        curr_ids = {rid for rid, _ in parsed}
        new_ids = sorted(curr_ids - prev_ids)
        kept_count = len(curr_ids & prev_ids)
        new_ok = len(new_ids) <= MAX_NEW_RULES_PER_ROUND
        retain_ok = True if not prev_ids else (kept_count * 2 >= len(prev_ids))
        inc_ok = new_ok and retain_ok
        if inc_ok:
            inc_detail = f"对比 {prev_ver}：新增 {len(new_ids)} 条，保留旧规则 {kept_count}/{len(prev_ids)} 条"
        else:
            inc_issues: list[str] = []
            if not new_ok:
                inc_issues.append(f"单轮新增 {len(new_ids)} 条超过上限 {MAX_NEW_RULES_PER_ROUND} 条")
            if not retain_ok:
                inc_issues.append(f"旧规则仅保留 {kept_count}/{len(prev_ids)} (<50%)，疑似整篇重写")
            inc_detail = "；".join(inc_issues)
        checks.append(CheckResult("防整篇重写（增量护栏）", inc_ok, inc_detail))
    else:
        checks.append(CheckResult("防整篇重写（增量护栏）", True, "尚无历史快照，基线跳过"))

    score = sum(1 for c in checks if c.passed)
    max_score = len(checks)
    return CaseReport("skills.md", score == max_score, score, max_score, checks)


def _append_log(track_dir: Path, row: str) -> None:
    log_path = track_dir / "evolution_log.md"
    existing = read_text_utf8(log_path) if log_path.exists() else LOG_HEADER
    if existing and not existing.endswith("\n"):
        existing += "\n"
    write_text_utf8(log_path, existing + row + "\n")


def record_snapshot(
    track_dir: Path,
    card_reports: list[CaseReport],
    skills_report: CaseReport,
    note: str,
    allow_regression: bool = False,
) -> bool:
    """Save current skills.md as a versioned snapshot after enforcing guardrails."""
    if not skills_report.passed:
        print("\n[拦截] skills.md 未通过规则护栏检查，拒绝保存快照：")
        for chk in skills_report.checks:
            if not chk.passed:
                print(f"  x {chk.name}: {chk.detail}")
        return False

    skills_path = track_dir / "skills.md"
    intent_path = track_dir / "intent.md"
    snapshots_dir = track_dir / "snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)

    prev_meta = load_latest_meta(track_dir)
    versions = list_snapshot_versions(track_dir)
    next_num = int(versions[-1][1:]) + 1 if versions else 0
    version = f"v{next_num:03d}"

    skills_text = read_text_utf8(skills_path)
    rule_count = count_skill_rules(skills_text)
    intent_hash = sha256_file(intent_path)[:12] if intent_path.exists() else "missing"

    total_cases = len(card_reports)
    passed_cases = sum(1 for r in card_reports if r.passed)
    pass_rate = round((passed_cases / total_cases) * 100.0, 1) if total_cases else 0.0
    total_score = sum(r.score for r in card_reports)
    total_max = sum(r.max_score for r in card_reports)
    avg_score_pct = round((total_score / total_max) * 100.0, 1) if total_max else 0.0
    case_pass_map = {r.case_id: r.passed for r in card_reports}

    regressions: list[str] = []
    if prev_meta:
        prev_map = prev_meta.get("case_pass_map", {})
        for cid, prev_ok in prev_map.items():
            if prev_ok and cid in case_pass_map and not case_pass_map[cid]:
                regressions.append(cid)

    if regressions and not allow_regression:
        print(f"\n[拦截] 检测到旧题退化: {', '.join(regressions)}")
        print("已拒绝保存新快照！你可以先修复卡片/规则，或回滚到上一版本：")
        print(f"  python runner.py rollback --to {prev_meta['version']}")
        print("如确属调整标准导致旧题变化，可追加 --allow-regression 强制存档。")
        return False

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    meta = {
        "version": version,
        "timestamp": timestamp,
        "intent_sha256_short": intent_hash,
        "skills_rule_count": rule_count,
        "passed_cases": passed_cases,
        "total_cases": total_cases,
        "pass_rate": pass_rate,
        "avg_score_pct": avg_score_pct,
        "case_pass_map": case_pass_map,
        "regressions": regressions,
        "note": note,
    }

    write_text_utf8(snapshots_dir / f"skills_{version}.md", skills_text)
    write_text_utf8(
        snapshots_dir / f"meta_{version}.json",
        json.dumps(meta, ensure_ascii=False, indent=2),
    )

    reg_text = "无" if not regressions else f"强制存档(退化: {', '.join(regressions)})"
    clean_note = note.replace("|", "/")
    log_row = (
        f"| {version} | {timestamp} | {intent_hash} | {rule_count} | "
        f"{passed_cases}/{total_cases} ({pass_rate}%) | {avg_score_pct}% | {reg_text} | {clean_note} |"
    )
    _append_log(track_dir, log_row)

    print(f"\n已保存快照 {version} -> {snapshots_dir / f'skills_{version}.md'}")
    print(f"intent.md 指纹: {intent_hash} | skills.md 规则数: {rule_count}/{MAX_SKILL_RULES}")
    if prev_meta and prev_meta.get("intent_sha256_short") != intent_hash:
        print("提示: 检测到 intent.md 指纹变化（你更新了自己的知识库家规）。")
    return True


def rollback_snapshot(track_dir: Path, version: str, dry_run: bool = False) -> None:
    """Restore skills.md from a saved snapshot version."""
    norm_ver = version if version.startswith("v") else f"v{int(version):03d}"
    snap_path = track_dir / "snapshots" / f"skills_{norm_ver}.md"
    if not snap_path.exists():
        available = ", ".join(list_snapshot_versions(track_dir)) or "无"
        raise FileNotFoundError(f"找不到快照 {snap_path}。可用版本: {available}")

    if dry_run:
        print(f"[DRY-RUN] 将把 {snap_path} 恢复到 {track_dir / 'skills.md'}（未实际写入）。")
        return

    content = read_text_utf8(snap_path)
    write_text_utf8(track_dir / "skills.md", content)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    _append_log(
        track_dir,
        f"| rollback->{norm_ver} | {timestamp} | - | {count_skill_rules(content)} | - | - | 已回滚 | 恢复到 {norm_ver} |",
    )
    print(f"已将 {track_dir.name}/skills.md 回滚到 {norm_ver}。")
