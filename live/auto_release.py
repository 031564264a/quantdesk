#!/usr/bin/env python3
"""本番への自動展開（12-16 19:18 オーナー指示「あいかわさんと全く同じにして」）。

あいかわさんは、試算でプラスの機会があれば AI がそのまま本番に出し、外れは止める（同時に約 450 体）。
quantdesk ではこれまでデプロイ・起動はオーナーだけだった（CLAUDE.md の 1）。オーナーの指示で、次の範囲だけをこのプログラムが自動で行う：

  対象：liq_flash_l2（Aave 系のフラッシュローン清算。失敗しても損はガス代だけ＝flashloan_revert。承認ファイル・関門は既にある）の
        市場（bot.CHAINS と targets.json。targets.json には作り手がオンチェーンの確認と直前ブロックの再現を通した市場だけが入る）。
  すること：契約がまだ無い市場に FlashLiquidator をデプロイし、/etc/quantdesk/liq_flash_l2.env に CONTRACT_<市場>= を書き、本番 bot を再起動する。

オーナーの手に残すもの（このプログラムは触らない・変えない）：
  - 入口のスイッチ /etc/quantdesk/AUTO_RELEASE（オーナーが作る。無ければ何もしない）と停止スイッチ /etc/quantdesk/KILL（あれば何もしない）
  - live/limits.yaml（損失の上限・チェーンごとのガスの上限）。max_gas_gwei が 0 のチェーンには出さない。表に無いチェーンは金額の上限だけで守る（12-22 オーナー指示「許可されたチェーンの一覧は取り下げ。選択肢を狭めたくない」）
  - 入金（残高が足りないチェーンは「入金待ち」と記録して飛ばす）
  - 鍵（KMS の署名は deploy_contract.py の中で。このプログラムは鍵の値を読まない。キー ID は公開情報）
上限：デプロイの回数は無制限（12-19 オーナー指示。前は 1 日 3 回）、デプロイのガス代の 1 日の上限も無し（12-22 オーナー指示。残高が足りないときと、その日に失敗した市場は出さない）。
qd-sync（root、15 分ごと）が実行する。記録は wiki/status/auto_release.json。
"""
import json
import os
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
# 12-19 23:35 オーナー指示「1 日 3 回のデプロイ上限は無くしてください」：0＝回数の上限なし。費用の上限（1 回・1 日の n_daily_loss_usd）は残る
MAX_DEPLOYS_PER_DAY = 0
# 12-16 23:49 オーナー指示「本番へのデプロイ等はあなたがするように」：Morpho（Base）の契約が古い版なら、新しい版を入れ直して再起動する
MORPHO_DIR = ROOT / "live" / "bots" / "liq_morpho_base"
MORPHO_ENV = ETC / "liq_morpho_base.env"
MORPHO_SERVICE = "qd-live-liq-morpho-base"
RELAY = "http://127.0.0.1:8545/live/"
# 12-23 04:26 オーナー許可「担保を分けて売る契約に、Polygon の本番を入れ替えてよいか → おねがいします」：入れ替えてよいのはこの市場だけ
# 12-23 13:17 オーナー指示「利益が出る方を優先します」（問い：Polygon の清算の契約を、DODO でも売れる新しい版に入れ替えてよいか）：DODO 版にもう 1 度だけ
SPLIT_MARKETS = ("polygon",)
SPLIT_ART = "FlashLiquidatorDodo.json"
SPLIT_NOT_BEFORE = 1797984600      # 2026-12-23 09:10 JST。同じ POL を使う RAIN（09:00）の値段を下げないように、その後で入れ替える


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
    # 12-19 meta（P91）：CHAINS = { … } の中だけを読む。前はファイル全体を読み、CASH_TOKENS の "gnosis": { を市場と取り違えていた
    src = (BOT_DIR / "bot.py").read_text(encoding="utf-8")
    blk = re.search(r'^CHAINS = \{\n(.*?)^\}', src, re.M | re.S)
    names = set(re.findall(r'^\s{4}"([a-z0-9@_-]+)":\s*\{', blk.group(1) if blk else "", re.M))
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


def code_at(chain, addr):
    import requests
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getCode", "params": [addr, "latest"]},
                      headers={"X-QD-Caller": "auto_release", "X-QD-Fresh": "1"}, timeout=20).json()
    if not isinstance(j.get("result"), str):      # 12-23：読めなかったのを「中身が違う」と取り違えて、もう 1 つデプロイしない
        raise RuntimeError(f"eth_getCode {str(j.get('error'))[:120]}")
    return j["result"].lower()


def run_morpho_deploy(key_id, send):
    cmd = ["sudo", "-u", "ubuntu", "env", f"KMS_KEY_ID={key_id}", "AWS_REGION=us-east-1", PY, "deploy_contract.py"]
    if send:
        cmd.append("--send")
    r = subprocess.run(cmd, cwd=MORPHO_DIR, capture_output=True, text=True, timeout=400)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def save_state(st):
    """状態を別のファイルに書いて入れ替える（書きかけを残さない）。失敗したら例外のまま上げる。"""
    tmp = STATE.with_name(STATE.name + ".tmp")
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    os.replace(tmp, STATE)


def morpho_redeploy(report, today, limits, save=lambda: None, deploy=run_morpho_deploy, code=code_at):
    """Morpho（Base）の契約がリポジトリの版（MorphoLiquidator.json の deployedBytecode）と違えば入れ直す。"""
    env = read_env(MORPHO_ENV)
    key_id = env.get("KMS_KEY_ID")
    if not key_id:
        report["morpho"] = "liq_morpho_base.env に KMS_KEY_ID が無い"
        return False
    if limits.get("max_gas_gwei", {}).get("base", 0) <= 0:
        report["morpho"] = "limits_missing（base）"
        return False
    want = json.loads((MORPHO_DIR / "MorphoLiquidator.json").read_text())["deployedBytecode"].lower()
    want = want if want.startswith("0x") else "0x" + want
    cur = env.get("CONTRACT_BASE", "")
    have = code("base", cur) if cur else None
    if have is not None and len(have) <= 2:      # 読めなかった：もう 1 つデプロイしない
        report["morpho"] = f"code_unreadable {cur}（何もしない）"
        return False
    if cur and have == want:
        report["morpho"] = f"latest {cur}"
        return False
    if MAX_DEPLOYS_PER_DAY and today["deploys"] >= MAX_DEPLOYS_PER_DAY:
        report["morpho"] = "daily_cap"
        return False
    rc, out = deploy(key_id, False)
    bal, cost = parse_estimate(out)
    if rc or bal is None:
        report["morpho"] = "estimate_failed：" + (out.strip().splitlines() or [""])[-1][:160]
        return False
    if bal < cost:
        report["morpho"] = f"deposit_needed（残高 ${bal:.4f} < 費用の見積もり ${cost:.4f}）"
        return False
    if "liq_morpho_base" in today.setdefault("deploy_failed", []):
        report["morpho"] = "deploy_failed（今日はもう出さない）"
        return False
    today["deploy_failed"].append("liq_morpho_base")      # 送る前に印を残す（P138）。成功したら外す
    save()
    rc, out = deploy(key_id, True)
    today["deploys"] += 1
    today["spent_est_usd"] = round(today["spent_est_usd"] + cost, 4)
    addr = re.search(r"status 0x1 契約のアドレス: (0x[0-9a-fA-F]{40})", out)
    if rc or not addr:
        report["morpho"] = "deploy_failed：" + (out.strip().splitlines() or [""])[-1][:160]
        return False
    today["deploy_failed"].remove("liq_morpho_base")
    old = MORPHO_ENV.read_text() if MORPHO_ENV.exists() else ""
    MORPHO_ENV.write_text(re.sub(r"(?m)^CONTRACT_BASE=.*\n?", "", old).rstrip("\n") +
                          f"\n# {jst()} auto_release（オーナー指示 12-16 23:49）。前の契約 {cur or 'なし'}\nCONTRACT_BASE={addr.group(1)}\n")
    report["morpho"] = f"deployed {addr.group(1)}（前 {cur or 'なし'}）"
    report["deployed"].append({"market": "liq_morpho_base", "contract": addr.group(1), "cost_est_usd": cost, "t": jst()})
    subprocess.run(["systemctl", "restart", MORPHO_SERVICE], capture_output=True, timeout=60)
    return True


def split_redeploy(report, today, limits, save=lambda: None, deploy=run_deploy, code=code_at, now=None):
    """Polygon の契約を、担保を分けて売り DODO でも売れる版（SPLIT_ART）に 1 度だけ入れ替える。新しい契約の中身を確かめてから切り替える。前の契約は残る。"""
    changed = False
    for m in SPLIT_MARKETS:
        env, chain, tag = read_env(ENV), m.split("@")[0], m + ":dodo"
        cur, key_id = env.get(env_key(m), ""), env.get("KMS_KEY_ID")
        if not cur or not key_id or limits.get("max_gas_gwei", {}).get(chain, 1) <= 0:
            continue
        if (now or time.time()) < SPLIT_NOT_BEFORE:
            report["split_" + m] = "09:10 JST まで待つ（RAIN の後）"
            continue
        norm = lambda c: c.lower().removeprefix("0x")  # noqa: E731
        want = norm(json.loads((BOT_DIR / SPLIT_ART).read_text())["deployedBytecode"])
        have = norm(code(chain, cur))
        if not have:
            report["split_" + m] = f"code_unreadable {cur}（今の契約を読めない。何もしない）"
            continue
        if have == want:
            report["split_" + m] = f"latest {cur}"
            continue
        if tag in today.setdefault("deploy_failed", []):
            report["split_" + m] = "deploy_failed（今日はもう出さない）"
            continue
        rc, out = deploy(m, key_id, False)
        bal, cost = parse_estimate(out)
        if rc or bal is None or bal < cost:
            report["split_" + m] = f"deposit_needed（残高 ${bal:.4f} < 費用の見積もり ${cost:.4f}）" if bal is not None and not rc else "estimate_failed：" + (out.strip().splitlines() or [""])[-1][:160]
            continue
        today["deploy_failed"].append(tag)      # 送る前に印を残す（P138）。成功したら外す
        save()
        try:
            rc, out = deploy(m, key_id, True)
        except Exception as e:  # noqa: BLE001
            rc, out = 1, f"{type(e).__name__} {str(e)[:120]}"
        today["deploys"] += 1
        today["spent_est_usd"] = round(today["spent_est_usd"] + cost, 4)
        addr = re.search(r"status 0x1 契約のアドレス: (0x[0-9a-fA-F]{40})", out)
        if rc or not addr:
            report["split_" + m] = "deploy_failed：" + (out.strip().splitlines() or [""])[-1][:160]
            continue
        for _ in range(5):                      # 送った直後は、まだ中身を返さない提供元がある
            try:
                same = norm(code(chain, addr.group(1))) == want
            except Exception:  # noqa: BLE001
                same = False
            if same:
                break
            time.sleep(3)
        if not same:
            report["split_" + m] = f"code_mismatch {addr.group(1)}（切り替えない。今日はもう出さない）"
            continue
        body = re.sub(rf"(?m)^{env_key(m)}=.*\n?", "", ENV.read_text()).rstrip("\n")
        tmp = ENV.with_name(ENV.name + ".tmp")      # 途中で止まっても設定を失わないように、別のファイルに書いて入れ替える
        tmp.write_text(body + f"\n# {jst(now)} auto_release（オーナー許可 12-23 13:17）。前の契約 {cur}\n{env_key(m)}={addr.group(1)}\n")
        st = ENV.stat()
        os.chmod(tmp, st.st_mode & 0o777)
        if hasattr(os, "chown"):
            os.chown(tmp, st.st_uid, st.st_gid)
        os.replace(tmp, ENV)
        today["deploy_failed"].remove(tag)      # 設定を書き終えてから外す（書けなかったときに、同期のたびに出し直さない）
        report["split_" + m] = f"deployed {addr.group(1)}（前 {cur}）"
        report["deployed"].append({"market": tag, "contract": addr.group(1), "cost_est_usd": cost, "t": jst(now)})
        changed = True
    return changed


def main(deploy=run_deploy, now=None, morpho=morpho_redeploy, split=split_redeploy):
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 9 * 3600))
    try:
        st = json.loads(STATE.read_text()) if STATE.exists() else {}
    except Exception as e:  # noqa: BLE001
        # 空とみなすと「今日はもう出さない」の印が消えるので、読めないときは何もしない（状態も書き換えない）
        report = {"updated": jst(now), "markets": {}, "deployed": [], "note": f"state_unreadable {str(e)[:120]}。何もしない"}
        print(json.dumps(report, ensure_ascii=False))
        return report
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
        if gwei.get(chain, 1) <= 0:      # 表に無いチェーンも出す（12-22 オーナー指示）。0 と書いたチェーンだけ出さない
            report["markets"][m] = "chain_off（limits.yaml の max_gas_gwei が 0）"
            continue
        if MAX_DEPLOYS_PER_DAY and today["deploys"] >= MAX_DEPLOYS_PER_DAY:
            report["markets"][m] = "daily_cap（今日のデプロイ上限）"
            continue
        rc, out = deploy(m, key_id, False)
        bal, cost = parse_estimate(out)
        if rc or bal is None:
            report["markets"][m] = "estimate_failed：" + out.strip().splitlines()[-1][:160] if out.strip() else "estimate_failed"
            continue
        # 12-22 オーナー指示「費用と残高…これは消して」：デプロイ費の 1 日の上限と残高 1.5 倍は無し。残高が足りないと出せないのでそれだけ見る
        if bal < cost:
            report["markets"][m] = f"deposit_needed（残高 ${bal:.4f} < 費用の見積もり ${cost:.4f}）"
            continue
        if m in today.setdefault("deploy_failed", []):          # 失敗を同期のたびに繰り返して残高を使い切らない
            report["markets"][m] = "deploy_failed（今日はもう出さない）"
            continue
        # P138：送る前に印を残す（途中で止められても、3 分ごとに出し直さない）。成功したら外す。残せなければ送らない
        today["deploy_failed"].append(m)
        try:
            save_state(st)
        except Exception as e:  # noqa: BLE001
            today["deploy_failed"].remove(m)
            report["markets"][m] = f"state_unwritable {str(e)[:120]}（送らない）"
            continue
        try:
            rc, out = deploy(m, key_id, True)
        except Exception as e:  # noqa: BLE001
            rc, out = 1, f"{type(e).__name__} {str(e)[:120]}"     # 時間切れなど。送れたか分からないので印は残す
        addr = re.search(r"status 0x1 契約のアドレス: (0x[0-9a-fA-F]{40})", out)
        today["deploys"] += 1
        today["spent_est_usd"] = round(today["spent_est_usd"] + cost, 4)
        if rc or not addr:
            report["markets"][m] = "deploy_failed：" + (out.strip().splitlines() or [""])[-1][:160]
            continue
        today["deploy_failed"].remove(m)
        with open(ENV, "a") as f:
            f.write(f"\n# {jst(now)} auto_release（オーナー指示 12-16 19:18）\n{env_key(m)}={addr.group(1)}\n")
        report["markets"][m] = f"deployed {addr.group(1)}"
        report["deployed"].append({"market": m, "contract": addr.group(1), "cost_est_usd": cost, "t": jst(now)})
        st.setdefault("history", []).append(report["deployed"][-1])
        changed = True
    try:
        changed = split(report, today, limits, lambda: save_state(st), deploy=deploy, now=now) or changed
    except Exception as e:  # noqa: BLE001
        report["split_error"] = f"{type(e).__name__} {str(e)[:160]}"
    if changed:
        subprocess.run(["systemctl", "restart", SERVICE], capture_output=True, timeout=60)
        report["restarted"] = SERVICE
    try:
        morpho(report, today, limits, lambda: save_state(st))
    except Exception as e:  # noqa: BLE001
        report["morpho"] = f"error {str(e)[:160]}"
    report["today"] = today
    return finish(report, st)


def finish(report, st):
    try:
        save_state(st)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    except Exception:  # noqa: BLE001
        pass
    print(json.dumps(report, ensure_ascii=False)[:800])
    return report


if __name__ == "__main__":
    main()
