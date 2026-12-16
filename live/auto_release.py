#!/usr/bin/env python3
"""本番への自動展開（12-16 19:18 オーナー指示「あいかわさんと全く同じにして」）。

あいかわさんは、試算でプラスの機会があれば AI がそのまま本番に出し、外れは止める（同時に約 450 体）。
quantdesk ではこれまでデプロイ・起動はオーナーだけだった（CLAUDE.md の 1）。オーナーの指示で、次の範囲だけをこのプログラムが自動で行う：

  対象：liq_flash_l2（Aave 系のフラッシュローン清算。失敗しても損はガス代だけ＝flashloan_revert。承認ファイル・関門は既にある）の
        市場（bot.CHAINS と targets.json。targets.json には作り手がオンチェーンの確認と直前ブロックの再現を通した市場だけが入る）。
  すること：契約がまだ無い市場に FlashLiquidator をデプロイし、/etc/quantdesk/liq_flash_l2.env に CONTRACT_<市場>= を書き、本番 bot を再起動する。

オーナーの手に残すもの（このプログラムは触らない・変えない）：
  - 入口のスイッチ /etc/quantdesk/AUTO_RELEASE（オーナーが作る。無ければ何もしない）と停止スイッチ /etc/quantdesk/KILL（あれば何もしない）
  - live/limits.yaml（損失の上限・チェーンごとのガスの上限）。max_gas_gwei が 0 か無いチェーンには出さない
  - 入金（残高が足りないチェーンは「入金待ち」と記録して飛ばす）
  - 鍵（KMS の署名は deploy_contract.py の中で。このプログラムは鍵の値を読まない。キー ID は公開情報）
上限：デプロイは 1 日 MAX_DEPLOYS_PER_DAY 回まで、デプロイのガス代の見積もりの合計は 1 日 n_daily_loss_usd まで。
qd-sync（root、15 分ごと）が実行する。記録は wiki/status/auto_release.json。
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir() else Path(__file__).resolve().parents[1]
ETC = Path("/etc/quantdesk")
SWITCH = ETC / "AUTO_RELEASE"
KILL = ETC / "KILL"
ENV = ETC / "liq_flash_l2.env"
BOT_DIR = ROOT / "live" / "bots" / "liq_flash_l2"
PY = "/home/ubuntu/qd/bin/python"
SERVICE = "qd-live-liq-flash-l2"
STATE = ROOT / "live" / "auto_release_state.json"
OUT = ROOT / "wiki" / "status" / "auto_release.json"
MAX_DEPLOYS_PER_DAY = 3


def jst(t=None):
    return time.strftime("%Y-%m-%d %H:%M JST", time.gmtime((t or time.time()) + 9 * 3600))


def load_limits(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith("{"):
            out[k.strip()] = {a.strip(): float(b) for a, b in (p.split(":") for p in v.strip("{}").split(",") if ":" in p)}
        elif v:
            try:
                out[k.strip()] = float(v)
            except ValueError:
                out[k.strip()] = v
    return out


def read_env(path):
    env = {}
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def markets():
    """本番 bot が知っている市場（bot.CHAINS の名前と targets.json のキー）。"""
    names = set(re.findall(r'^\s{4}"([a-z0-9@_-]+)":\s*\{', (BOT_DIR / "bot.py").read_text(), re.M))
    try:
        names |= set(json.loads((BOT_DIR / "targets.json").read_text()))
    except Exception:  # noqa: BLE001
        pass
    return sorted(names)


def env_key(m):
    return "CONTRACT_" + m.upper().replace("@", "_")


def run_deploy(market, key_id, send):
    cmd = ["sudo", "-u", "ubuntu", "env", f"KMS_KEY_ID={key_id}", "AWS_REGION=us-east-1", PY, "deploy_contract.py", market]
    if send:
        cmd.append("--send")
    r = subprocess.run(cmd, cwd=BOT_DIR, capture_output=True, text=True, timeout=400)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def parse_estimate(out):
    m = re.search(r"残高 \$([0-9.]+) .*上限の費用 \$([0-9.]+)", out)
    return (float(m.group(1)), float(m.group(2))) if m else (None, None)


def main(deploy=run_deploy, now=None):
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 9 * 3600))
    try:
        st = json.loads(STATE.read_text())
    except Exception:  # noqa: BLE001
        st = {}
    st.setdefault("days", {})
    today = st["days"].setdefault(day, {"deploys": 0, "spent_est_usd": 0.0})
    report = {"updated": jst(now), "switch": SWITCH.exists(), "kill": KILL.exists(), "markets": {}, "deployed": []}
    if not SWITCH.exists() or KILL.exists():
        report["note"] = "入口のスイッチ /etc/quantdesk/AUTO_RELEASE が無い（オーナーが作る）か、停止スイッチがある。何もしない"
        return finish(report, st)
    limits = load_limits(ROOT / "live" / "limits.yaml")
    gwei = limits.get("max_gas_gwei", {})
    env = read_env(ENV)
    key_id = env.get("KMS_KEY_ID")
    if not key_id:
        report["note"] = "liq_flash_l2.env に KMS_KEY_ID が無い"
        return finish(report, st)
    changed = False
    for m in markets():
        chain = m.split("@")[0]
        if env.get(env_key(m)):
            report["markets"][m] = "live"
            continue
        if gwei.get(chain, 0) <= 0:
            report["markets"][m] = "limits_missing（limits.yaml の max_gas_gwei に無いか 0。オーナーが足す）"
            continue
        if today["deploys"] >= MAX_DEPLOYS_PER_DAY:
            report["markets"][m] = "daily_cap（今日のデプロイ上限）"
            continue
        rc, out = deploy(m, key_id, False)
        bal, cost = parse_estimate(out)
        if rc or bal is None:
            report["markets"][m] = "estimate_failed：" + out.strip().splitlines()[-1][:160] if out.strip() else "estimate_failed"
            continue
        if bal < cost * 1.5:
            report["markets"][m] = f"deposit_needed（残高 ${bal:.4f} < 費用の見積もり ${cost:.4f} の 1.5 倍）"
            continue
        if today["spent_est_usd"] + cost > limits.get("n_daily_loss_usd", 0):
            report["markets"][m] = "daily_loss_cap（今日のデプロイ費用が n_daily_loss_usd を超える）"
            continue
        rc, out = deploy(m, key_id, True)
        addr = re.search(r"status 0x1 契約のアドレス: (0x[0-9a-fA-F]{40})", out)
        today["deploys"] += 1
        today["spent_est_usd"] = round(today["spent_est_usd"] + cost, 4)
        if rc or not addr:
            report["markets"][m] = "deploy_failed：" + (out.strip().splitlines() or [""])[-1][:160]
            continue
        with open(ENV, "a") as f:
            f.write(f"\n# {jst(now)} auto_release（オーナー指示 12-16 19:18）\n{env_key(m)}={addr.group(1)}\n")
        report["markets"][m] = f"deployed {addr.group(1)}"
        report["deployed"].append({"market": m, "contract": addr.group(1), "cost_est_usd": cost, "t": jst(now)})
        st.setdefault("history", []).append(report["deployed"][-1])
        changed = True
    if changed:
        subprocess.run(["systemctl", "restart", SERVICE], capture_output=True, timeout=60)
        report["restarted"] = SERVICE
    report["today"] = today
    return finish(report, st)


def finish(report, st):
    try:
        STATE.write_text(json.dumps(st, indent=1, ensure_ascii=False))
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    except Exception:  # noqa: BLE001
        pass
    print(json.dumps(report, ensure_ascii=False)[:800])
    return report


if __name__ == "__main__":
    main()
