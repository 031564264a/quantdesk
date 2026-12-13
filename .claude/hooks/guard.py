#!/usr/bin/env python3
"""PreToolUse フック：お金と鍵に関わる危険な操作を AI に実行させない（CLAUDE.md の 1 を強制）。

止めるもの（exit 2 で拒否し、理由を返す）:
- 秘密情報を直接読む・署名する：aws secretsmanager get-secret-value / aws kms sign / cast wallet / seth
- 本番の承認・停止スイッチに触る：/etc/quantdesk/live-approved、/etc/quantdesk/KILL
- 本番 bot を起動・有効化する：systemctl start|enable|restart qd-live-*
- 本番の損失上限 live/limits.yaml の書き換え
- 秘密鍵・シードフレーズらしい文字列の書き込み（0x+64桁16進、PRIVATE_KEY=、MNEMONIC=、12/24語の英単語列）
- main への force push
起動スクリプト（*/run.sh、start_relay.sh）の中で鍵を読むコードは許可するが、その実行結果を表示させない。
"""
import json
import re
import sys

try:
    ev = json.load(sys.stdin)
except Exception:  # noqa: BLE001
    sys.exit(0)
tool = ev.get("tool_name", "")
inp = ev.get("tool_input", {}) or {}
path = str(inp.get("file_path") or inp.get("notebook_path") or "")
text = " ".join(str(inp.get(k, "")) for k in ("command", "content", "new_string", "new_source"))
for e in inp.get("edits", []) or []:
    text += " " + str(e.get("new_string", ""))


def deny(reason):
    print(f"quantdesk guard: {reason}（CLAUDE.md のルール。オーナーが自分で行ってください）", file=sys.stderr)
    sys.exit(2)


cmd = str(inp.get("command", ""))
if tool == "Bash":
    if re.search(r"secretsmanager\s+get-secret-value", cmd) and not re.search(r"(^|\s)(bash\s+)?\S*(run|start_relay)\.sh\b", cmd):
        deny("Secrets Manager の値を直接読むことは禁止")
    if re.search(r"\bkms\s+sign\b|\bcast\s+wallet\b|\bcast\s+send\b|\bseth\s+send\b", cmd):
        deny("署名・送金の実行は禁止")
    if re.search(r"systemctl\s+(start|enable|restart|reenable)\b[^;&|]*qd-live", cmd):
        deny("本番 bot の起動・有効化は禁止")
    if re.search(r"git\s+push\b[^;&|]*(--force|-f\b|\+main)", cmd):
        deny("force push は禁止")
if "/etc/quantdesk/live-approved" in text or "/etc/quantdesk/KILL" in text or "/etc/quantdesk/live-approved" in path:
    deny("本番の承認ファイルと停止スイッチはオーナーだけが扱う")
if re.search(r"(^|/)live/limits\.yaml$", path) or re.search(r"(>|tee\s+|sed\s+-i[^;]*)\s*\S*live/limits\.yaml", cmd):
    deny("本番の損失上限 live/limits.yaml はオーナーだけが変える")
if re.search(r"(?i)(private[_ ]?key|secret[_ ]?key|PRIVATE_KEY|MNEMONIC|SEED_PHRASE)\s*[=:]\s*['\"]?(0x)?[0-9a-fA-F]{64}", text) \
        or re.search(r"(?i)(MNEMONIC|SEED_PHRASE)\s*[=:]\s*['\"]?([a-z]+\s+){11,23}[a-z]+", text):
    deny("秘密鍵・シードフレーズの書き込みは禁止")
sys.exit(0)
