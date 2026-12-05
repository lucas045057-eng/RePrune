# 个人知识库（Intent + RSI 极简实验台）

这是一个**零第三方依赖**、专门用于日常整理个人资料（文章、网页摘录、随手笔记）的极简实验场——无需配置 API Key，直接在对话里就能跑通「立家规 → 干活整理 → 铁面验货 → 写错题本 → 存档防退化」的完整闭环。

卡片采用**「固定抬头 + 自由正文」**结构：既保证前 3 秒速览与标签检索习惯稳定，又不限制大模型在正文里的排版与深度发挥。

---

## 一、目录结构

```text
personal/
├── intent.md          # 【不可变家规】只由你修改：固定抬头格式、评级标准、品味与事实底线（AI 只读不改）
├── critic.md          # 【可选毒舌编辑】第 2 层 4 题是非审稿清单（只评品味与主线，不限格式字数）
├── skills.md          # 【可进化错题本】AI 增量沉淀经验（受条数、字数、防重写等硬护栏限制）
├── inbox/             # 【待整理收件箱】把你的原始文章/笔记存成 .txt 丢进来
├── cards/             # 【整理后的知识卡片】AI 生成的 Markdown 卡片（自带 1 通过 + 1 失败示例）
├── snapshots/         # 【历史版本档案】每轮保存的 skills_vNNN.md 与成绩单
├── evolution_log.md   # 【演化日志】记录每一版的通过率、规则数与退化检查
└── verify_personal.py # 【铁面双护栏脚本】只卡「固定抬头完整」和「> 原文引用防幻觉」2 项底线
```

---

## 二、3 条命令快速上手

在项目根目录打开终端（PowerShell）：

```powershell
# 1. 查看当前状态
python runner.py status

# 2. 跑一次铁面验货（只查固定抬头 + 原文引用防幻觉 + skills.md 护栏）
python runner.py verify

# 3. 可选第 2 层：用“毒舌编辑”4 题是非清单审阅品味与主线（支持 --case 指定单篇）
python runner.py critic

# 4. 进化后存档（若护栏不通过或旧卡片退化，会自动拦截）
python runner.py snapshot --note "v001 说明"

# 需要时一键回滚到上一版
python runner.py rollback --to v000
```

---

## 三、平时怎么在聊天里用？

1. **丢入你的真实资料**：把平时收藏的文章、长消息或手机备忘录存成 `personal/inbox/my_note_01.txt`。
2. **让 AI 干活（Student）**：
   > “请读取 `personal/intent.md` 和 `personal/skills.md`，把 `personal/inbox/` 里的资料整理成卡片写入 `personal/cards/<文件名>.md`，不要修改 `intent.md` 或 `verify_personal.py`。”
3. **运行验货**：在终端跑 `python runner.py verify`，确认抬头完整且没有瞎编引文。
4. **可选“毒舌编辑”审稿（第 2 层）**：想抽查正文质量时，直接在聊天里发：
   > “请扮演毒舌编辑，读取 `personal/critic.md` 和 `personal/intent.md`，对照 `personal/inbox/` 原文审阅 `personal/cards/` 里的卡片，严格按 4 题是非清单先写理由再判 PASS/FAIL。”
5. **复盘写错题本（Teacher）**：如果你觉得正文总结得太水或重点偏了，把吐槽或审稿建议告诉 AI，让它只往 `personal/skills.md` 增量补 1~2 条通用规则（不要出现具体文件名，也不要整篇重写），再重跑并 `snapshot` 存档。
