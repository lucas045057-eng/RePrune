"""Optional zero-dependency OpenAI-compatible batch runner for personal/inbox."""

import json
import os
from pathlib import Path
import urllib.error
import urllib.request

from core.verifier_base import read_text_utf8, write_text_utf8


def _call_chat_completion(api_base: str, api_key: str, model: str, system_prompt: str, user_prompt: str) -> str:
    url = api_base.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body["choices"][0]["message"]["content"]


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
    return stripped


def run_batch(track_dir: Path) -> int:
    """Process all .txt notes in personal/inbox/ into personal/cards/*.md."""
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    api_base = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1").strip()
    model = os.environ.get("LLM_MODEL", "").strip()

    if not api_key or not model:
        print("当前尚未配置大模型 API 环境变量，因此未执行批量调用。")
        print("平时你直接把 personal/inbox/ 里的资料交给对话里的 AI 处理即可，无需 API Key。")
        print("\n如果以后想一键批量整理全部资料，可在 PowerShell 设置环境变量后运行：")
        print('  $env:LLM_API_BASE = "https://api.openai.com/v1"')
        print('  $env:LLM_API_KEY  = "你的API密钥"')
        print('  $env:LLM_MODEL    = "你的模型名称"')
        print("  python runner.py run-batch")
        return 0

    intent_text = read_text_utf8(track_dir / "intent.md")
    skills_text = read_text_utf8(track_dir / "skills.md")
    inbox_dir = track_dir / "inbox"
    cards_dir = track_dir / "cards"

    system_prompt = (
        "你是一个严格遵守规范的个人知识整理助手。请完整阅读并遵守下方不可变家规（intent.md）"
        "以及可复用经验手册（skills.md），只输出最终要求的 Markdown 卡片内容，不要加多余解释。\n\n"
        f"=== intent.md ===\n{intent_text}\n\n=== skills.md ===\n{skills_text}"
    )

    note_files = sorted(inbox_dir.glob("*.txt"))
    if not note_files:
        print(f"{inbox_dir} 中没有待整理的 .txt 资料。")
        return 1

    for note_file in note_files:
        note_id = note_file.stem
        note_text = read_text_utf8(note_file)
        user_prompt = f"资料编号: {note_id}\n\n请整理以下原始资料：\n\n{note_text}"
        print(f"正在调用模型整理 {note_id} ...")
        try:
            raw = _call_chat_completion(api_base, api_key, model, system_prompt, user_prompt)
        except urllib.error.URLError as exc:
            print(f"调用失败 ({note_id}): {exc}")
            return 1
        cleaned = _strip_code_fence(raw)
        out_path = cards_dir / f"{note_id}.md"
        write_text_utf8(out_path, cleaned + "\n")
        print(f"已写入 {out_path}")

    print("\n批量整理完成！请运行 python runner.py verify 检查结果。")
    return 0
