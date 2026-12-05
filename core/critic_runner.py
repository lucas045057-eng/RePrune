"""Optional Tier-2 LLM-as-a-Judge critic runner using personal/critic.md."""

import os
from pathlib import Path
import urllib.error

from core.api_runner_stub import _call_chat_completion
from core.verifier_base import read_text_utf8


def _resolve_target_cards(cards_dir: Path, case_id: str | None) -> list[Path]:
    if not cards_dir.exists():
        return []
    if case_id:
        stem = case_id[:-3] if case_id.endswith(".md") else case_id
        target = cards_dir / f"{stem}.md"
        return [target] if target.exists() else []
    return sorted(cards_dir.glob("*.md"))


def run_critic(track_dir: Path, case_id: str | None = None) -> int:
    """Run Tier-2 4-item binary checklist review via API or print chat-ready prompt."""
    critic_path = track_dir / "critic.md"
    intent_path = track_dir / "intent.md"
    cards_dir = track_dir / "cards"
    inbox_dir = track_dir / "inbox"

    if not critic_path.exists():
        print(f"找不到审稿清单文件: {critic_path}")
        return 1

    card_files = _resolve_target_cards(cards_dir, case_id)
    if not card_files:
        if case_id:
            print(f"在 {cards_dir} 中找不到卡片: {case_id}")
        else:
            print(f"{cards_dir} 中暂无可审阅的 .md 卡片。")
        return 1

    api_key = (os.environ.get("CRITIC_LLM_API_KEY") or os.environ.get("LLM_API_KEY") or "").strip()
    api_base = (
        os.environ.get("CRITIC_LLM_API_BASE")
        or os.environ.get("LLM_API_BASE")
        or "https://api.openai.com/v1"
    ).strip()
    model = (os.environ.get("CRITIC_LLM_MODEL") or os.environ.get("LLM_MODEL") or "").strip()

    if not api_key or not model:
        target_names = ", ".join(p.name for p in card_files)
        print("当前尚未配置大模型 API 环境变量，已进入【零配置对话审稿模式】。")
        print(f"待审阅卡片: {target_names}")
        print("\n直接把下面这段话发给当前对话里的 AI 即可完成第 2 层“毒舌编辑”审稿（可换用不同模型减少自恋偏心）：\n")
        print(
            "  请扮演毒舌编辑，读取 personal/critic.md 和 personal/intent.md，\n"
            f"  对照 personal/inbox/ 原文审阅 personal/cards/ 下的卡片（{target_names}），\n"
            "  严格按 4 题是非清单先写理由再判 PASS/FAIL。如有 FAIL，最多提 1 条可写进 personal/skills.md 的通用规则。"
        )
        print("\n如以后想通过命令行自动调用 API 审稿，可额外设置（支持与生成模型不同的异构裁判模型）：")
        print('  $env:CRITIC_LLM_API_BASE = "https://api.openai.com/v1"  # 不设则复用 LLM_API_BASE')
        print('  $env:CRITIC_LLM_API_KEY  = "你的API密钥"               # 不设则复用 LLM_API_KEY')
        print('  $env:CRITIC_LLM_MODEL    = "你的裁判模型名称"            # 不设则复用 LLM_MODEL')
        print("  python runner.py critic")
        return 0

    critic_text = read_text_utf8(critic_path)
    intent_text = read_text_utf8(intent_path) if intent_path.exists() else ""
    system_prompt = (
        "你是一位眼光挑剔但诚实的“毒舌编辑”审稿裁判。请严格遵守下方审稿清单（critic.md）"
        "与用户家规（intent.md），先写具体挑刺理由，再给出每项 PASS/FAIL 结论。\n\n"
        f"=== critic.md ===\n{critic_text}\n\n=== intent.md ===\n{intent_text}"
    )

    print(f"\n=== [毒舌编辑第 2 层审稿] 模型: {model} ===")
    for card_path in card_files:
        stem = card_path.stem
        source_path = inbox_dir / f"{stem}.txt"
        source_text = read_text_utf8(source_path) if source_path.exists() else "(未找到对应原文)"
        card_text = read_text_utf8(card_path)
        user_prompt = (
            f"case_id: {stem}\n\n"
            f"=== 原始资料 (inbox/{stem}.txt) ===\n{source_text}\n\n"
            f"=== 待审知识卡片 (cards/{stem}.md) ===\n{card_text}"
        )
        print(f"\n正在审阅 {stem} ...")
        try:
            verdict = _call_chat_completion(api_base, api_key, model, system_prompt, user_prompt)
        except urllib.error.URLError as exc:
            print(f"调用裁判模型失败 ({stem}): {exc}")
            return 1
        print(verdict.strip())

    return 0
