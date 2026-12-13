# live/（本番）
- `limits.yaml`：本番の損失上限。オーナーだけが変える。
- `gate.py`：本番 bot の起動前の関門（停止スイッチ・承認ファイル・上限・保証の名指し）。
- `bots/<name>/`：本番用 bot（paper から書き直したもの）。`requests/<name>.md`：本番化の申請書。
- 手順：`.claude/skills/live-release/SKILL.md`。ルール：`/CLAUDE.md`。
