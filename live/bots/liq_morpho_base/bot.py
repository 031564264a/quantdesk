"""liq_morpho_base：Morpho Blue（Base）の清算を 1 取引で行う本番用 bot（MODE=dryrun／send）。

なぜ（オーナー指示 2026-12-15 19:34「大手の活発な市場でも拾える利益は必ず拾い切る。手法ではなく利益を最優先」）：
  u_liq_missed の 24 時間で、遅い bot でも取れた清算（slow_catchable）は 14 市場で 1.99 ドル、そのうち 1.89 ドル（7 件）が Morpho Base。
  本番の liq_flash_l2 は Aave しか見ていないので、この分を取る。fast_morpho_base（paper）は見張り外の清算が 95/95 だった。
まねた相手：u_liq_missed の morpho_base の top_liquidators（Morpho の liquidate を呼んで稼いでいる清算者。wiki status/runner.scoreboard.json）。
  見張りと健全度の計算は bots/fast_morpho_base を写した（import はしない。bot は自己完結）。署名・上限は live/bots/liq_flash_l2 を写した。
仕組み：
  1. 60 秒ごとに Morpho API から Base の HF ≤ 1.15 の借り手を全部（最大 1,000）取る。20 秒ごとに量を読み直す。
  2. 新しいブロックごとに oracle の価格だけ読み、手元で健全度を計算。HF<1 の借り手は、清算の取引そのものを eth_call で試算する
     （dryrun は MorphoLiquidator を state override で仮のアドレスに置く。send はデプロイ済みの契約）。
  3. 利益（借入の資産で受け取る額）がガス代＋0.01 ドルを超えるなら、send は KMS で署名して送る。小さくても拾う（オーナー指示）。
最大損失の保証（guarantor: atomic_revert）：利益が minProfit 未満なら契約ごとリバート。失うのはガス代だけ。
  送る前に停止スイッチ・1 回と 1 日の損失上限・ガス価格の上限（live/limits.yaml）を確かめる。
"""
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent.parent
NAME = "liq_morpho_base"
MODE = os.environ.get("MODE", "dryrun")
LANE = "live" if MODE == "send" else "paper"
CHAIN = "base"
CHAIN_ID = 8453
RELAY = f"http://127.0.0.1:8545/{LANE}/{CHAIN}"
HDR = {"X-QD-Caller": NAME, "X-QD-Fresh": "1"}
KILL = Path("/etc/quantdesk/KILL")
API = "https://api.morpho.org/graphql"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"          # Morpho Blue（Base。bots/fast_morpho_base と同じ）
ROUTER = "0x2626664c2603336E57B271c5C0b26F421741e481"          # Uniswap SwapRouter02（Base、公式の配置一覧）
WETH = "0x4200000000000000000000000000000000000006"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
OWNER = os.environ.get("KMS_ADDRESS", "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3")
DRY_ADDR = "0x00000000000000000000000000000000000f1a55"
ART = json.loads((HERE / "MorphoLiquidator.json").read_text())
RUNTIME = ART["deployedBytecode"]
CONTRACT = os.environ.get("CONTRACT_BASE", "") if MODE == "send" else DRY_ADDR

HEAD_POLL_SEC = 0.3
WATCH_HF = 1.15
WATCH_SEC = 60
SNAP_SEC = 20
CHUNK = 120
FEES = (500, 100, 3000, 10000)
GAS_DRYRUN = 800_000
GAS_LIMIT_MAX = 2_000_000
L1_FEE_USD = 0.02
SAFETY_USD = 0.01           # 19:34 オーナー指示：小さくても利益が出るなら拾う
RETRY_SEC = 20              # 同じ借り手を試し直す間隔
RETRY_MAX_SEC = 640         # 12-15 21:20 Opus：試算が続けて失敗する借り手は間隔を倍々に（9 人に 20 秒ごと 8 回の eth_call を撃ち続けていた）
WATCH_PAGES = 5

Q = """query($c:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { healthFactor user{address}
  market{marketId lltv loanAsset{address decimals} collateralAsset{address decimals}}
  state{borrowAssets borrowAssetsUsd collateralUsd} } } }""" % WATCH_HF


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b if isinstance(b, bytes) else b.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


T_LIQ = "0x" + kec("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_PARAMS = sel("idToMarketParams(bytes32)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_LIQ = sel("liquidate((address,address,address,address,uint256),address,uint256,uint256,uint24,uint256)")
SESSION = requests.Session()


def load_limits(path=LIVE / "limits.yaml"):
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


# ---------- 損失の帳簿（日ごと、UTC） ----------
class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        try:
            self.d = json.loads(self.path.read_text())
        except Exception:  # noqa: BLE001
            self.d = {}

    def today(self):
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def loss_today(self):
        return self.d.get(self.today(), {}).get("loss_usd", 0.0)

    def add(self, loss_usd=0.0, profit_usd=0.0):
        day = self.d.setdefault(self.today(), {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})
        day["loss_usd"] = round(day["loss_usd"] + loss_usd, 6)
        day["profit_usd"] = round(day["profit_usd"] + profit_usd, 6)
        day["sent"] += 1
        self.path.write_text(json.dumps(self.d, indent=1))


def preflight(cost_cap_usd, limits, ledger, chain, max_fee_wei, base_fee_wei):
    """送ってよいかの最終確認。理由（文字列）を返す。None なら送ってよい。"""
    if KILL.exists():
        return "kill_switch"
    if cost_cap_usd > limits.get("x_per_tx_usd", 0):
        return "gas_cost_over_per_tx_limit"
    if ledger.loss_today() + cost_cap_usd > limits.get("n_daily_loss_usd", 0):
        return "daily_loss_limit"
    cap_gwei = limits.get("max_gas_gwei", {}).get(chain, 0)
    if cap_gwei <= 0:
        return "chain_not_allowed"
    if max_fee_wei > cap_gwei * 1e9 or base_fee_wei > cap_gwei * 1e9:
        return "gas_price_over_cap"
    return None


# ---------- 署名（EIP-1559、KMS） ----------
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def der_to_rs(der):
    """KMS が返す DER の ECDSA 署名を (r, s) にする。s は小さい側にそろえる（EIP-2）。"""
    assert der[0] == 0x30
    i = 2 if der[1] < 0x80 else 2 + (der[1] & 0x7F)
    assert der[i] == 0x02
    lr = der[i + 1]
    r = int.from_bytes(der[i + 2:i + 2 + lr], "big")
    j = i + 2 + lr
    assert der[j] == 0x02
    ls = der[j + 1]
    s = int.from_bytes(der[j + 2:j + 2 + ls], "big")
    if s > SECP_N // 2:
        s = SECP_N - s
    return r, s


def recover_v(digest, r, s, address):
    from eth_keys import keys
    for v in (0, 1):
        try:
            pub = keys.Signature(vrs=(v, r, s)).recover_public_key_from_msg_hash(digest)
        except Exception:  # noqa: BLE001
            continue
        if pub.to_checksum_address().lower() == address.lower():
            return v
    raise ValueError("signature does not match the KMS address")


class KmsSigner:
    """秘密鍵は KMS の外に出ない。サーバーの EC2 ロールでだけ署名できる。"""

    def __init__(self, key_id, address):
        import boto3
        self.kms = boto3.client("kms", region_name=os.environ.get("AWS_REGION", "us-east-1"))
        self.key_id, self.address = key_id, address

    def sign_digest(self, digest):
        der = self.kms.sign(KeyId=self.key_id, Message=digest, MessageType="DIGEST",
                            SigningAlgorithm="ECDSA_SHA_256")["Signature"]
        r, s = der_to_rs(der)
        return recover_v(digest, r, s, self.address), r, s


def _addr(a):
    return bytes.fromhex(a[2:]) if a else b""


def tx_fields(tx):  # noqa: D103
    return [tx["chainId"], tx["nonce"], tx["maxPriorityFeePerGas"], tx["maxFeePerGas"], tx["gas"],
            _addr(tx["to"]), tx["value"], bytes.fromhex(tx["data"][2:]), []]


def sign_tx(tx, signer):
    """EIP-1559 のトランザクションに署名し、eth_sendRawTransaction に渡す 16 進を返す。"""
    import rlp  # 送信のときだけ使う（試し打ちでは不要）
    digest = kec(b"\x02" + rlp.encode(tx_fields(tx)))
    v, r, s = signer.sign_digest(digest)
    return "0x" + (b"\x02" + rlp.encode(tx_fields(tx) + [v, r, s])).hex()


# ---------- RPC ----------
def rpc(method, params, timeout=8):
    j = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=HDR,
                     timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:300])
    return j["result"]


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []), 15)[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), CHUNK):
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + CHUNK]]))
        out += decode(["(bool,bytes)[]"], ret)[0]
    return out


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(OWNER), slot(1): word(MORPHO), slot(2): word(ROUTER)}}}


def liq_data(mp, borrower, seized, shares, fee, min_profit):
    return S_LIQ + encode(["(address,address,address,address,uint256)", "address", "uint256", "uint256", "uint24", "uint256"],
                          [mp, borrower, seized, shares, fee, min_profit])


LOCK = threading.Lock()


def log_event(ev):
    with LOCK, open(HERE / f"{MODE}.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def to_assets(shares, total_assets, total_shares):
    """Morpho の toAssetsUp（借入）と同じ丸め。"""
    return (shares * (total_assets + 1) + (total_shares + 10 ** 6) - 1) // (total_shares + 10 ** 6)


def liquidatable(borrowed, collateral, price, lltv):
    """Morpho：借入 > 担保 × 価格 / 1e36 × lltv / 1e18 なら清算できる。"""
    return borrowed > collateral * price // 10 ** 36 * lltv // 10 ** 18


class Bot:
    def __init__(self, limits, ledger, signer):
        self.limits, self.ledger, self.signer = limits, ledger, signer
        try:
            self.s = json.loads((HERE / f"stats_{MODE}.json").read_text())
        except Exception:  # noqa: BLE001
            self.s = {}
        for k in ("blocks", "candidates", "sim_ok", "sim_positive", "sim_revert", "skipped", "sent", "landed", "reverted",
                  "errors", "liqs_seen", "liqs_watched", "liqs_unwatched"):
            self.s.setdefault(k, 0)
        self.s.setdefault("sim_best_net_usd", None)
        self.watch = {}       # key user:market -> dict(market, user, lltv, loan, coll, ldec, lpx)
        self.params = {}      # market -> (loan, coll, oracle, irm, lltv)
        self.snap, self.mkt = {}, {}
        self.tried = {}
        self.fails = {}       # 借り手ごとの続けての試算失敗の回数（間隔を倍々に）
        self.eth_usd = None
        self.last_watch = self.last_snap = self.last_logs = 0
        self.log_from = None
        self.last_head = None

    def refresh_watch(self):
        # 12-15 21:20 Opus：1 ページ（1,000 件）で上限に当たり（watching 1000）、他人の清算 2/2 が見張り外だった。
        # 2 ページ目から skip で続きを読む（最大 WATCH_PAGES ページ）。1 ページ目は従来の問い合わせのまま（skip 非対応でも壊れない）。
        items = []
        for page in range(WATCH_PAGES):
            q = Q if page == 0 else Q.replace("marketPositions(first:1000,", f"marketPositions(first:1000, skip:{page * 1000},")
            r = requests.post(API, json={"query": q, "variables": {"c": [CHAIN_ID]}}, timeout=30).json()
            if r.get("errors"):
                self.s["api_error"] = json.dumps(r["errors"])[:200]
                break
            got = ((r.get("data") or {}).get("marketPositions") or {}).get("items", [])
            items += got
            if len(got) < 1000:
                self.s.pop("api_error", None)
                break
        self.s["watch_pages"] = page + 1
        w = {}
        for it in items:
            m = it["market"]
            la, ca = m.get("loanAsset") or {}, m.get("collateralAsset") or {}
            if not la.get("address") or not ca.get("address"):
                continue
            # 12-15 20:25 Opus：API が Asset の価格欄を廃止（GRAPHQL_VALIDATION_FAILED で watching 0・candidates 0）。
            # 借入額の USD ÷ 借入量 で借入トークンの価格を出す。
            stt = it.get("state") or {}
            ldec = int(la.get("decimals") or 18)
            bamt = float(stt.get("borrowAssets") or 0) / 10 ** ldec
            if bamt <= 0:
                continue
            lpx = float(stt.get("borrowAssetsUsd") or 0) / bamt
            key = f"{it['user']['address'].lower()}:{m['marketId'].lower()}"
            w[key] = {"market": m["marketId"].lower(), "user": it["user"]["address"].lower(), "lltv": int(m["lltv"]),
                      "loan": la["address"], "coll": ca["address"], "ldec": ldec,
                      "lpx": lpx, "debt_usd": float(stt.get("borrowAssetsUsd") or 0)}
        self.watch = w
        need = sorted({x["market"] for x in w.values()} - set(self.params))
        if need:
            res = multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need])
            for m, (ok, b) in zip(need, res):
                if ok:
                    self.params[m] = decode(["address", "address", "address", "address", "uint256"], b[:160])
        try:
            j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=10).json()
            self.eth_usd = float(j["coins"]["coingecko:ethereum"]["price"])
        except Exception:  # noqa: BLE001
            pass
        self.s["watching"] = len(w)

    def snapshot(self):
        mids = sorted({x["market"] for x in self.watch.values()})
        keys = list(self.watch)
        calls = [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids]
        calls += [(MORPHO, S_POS + bytes.fromhex(self.watch[k]["market"][2:]) + encode(["address"], [self.watch[k]["user"]]))
                  for k in keys]
        res = multicall(calls)
        mkt = {}
        for m, (ok, b) in zip(mids, res[:len(mids)]):
            if ok:
                v = decode(["uint128"] * 6, b[:192])
                mkt[m] = (v[2], v[3])
        snap = {}
        for k, (ok, b) in zip(keys, res[len(mids):]):
            if ok:
                _, bs, coll = decode(["uint256", "uint128", "uint128"], b[:96])
                snap[k] = (bs, coll)
        self.mkt, self.snap = mkt, snap

    def on_block(self, head):
        mids = sorted(m for m in self.mkt if m in self.params)
        oracles = sorted({self.params[m][2] for m in mids})
        if not oracles:
            return
        res = multicall([(o, S_PRICE) for o in oracles])
        px = {o: decode(["uint256"], b[:32])[0] for o, (ok, b) in zip(oracles, res) if ok}
        now = time.time()
        for k, w in self.watch.items():
            m = w["market"]
            if k not in self.snap or m not in self.mkt or m not in self.params:
                continue
            bs, coll = self.snap[k]
            if bs == 0 or coll == 0:
                continue
            p = self.params[m]
            if p[2] not in px:
                continue
            # 12-15 22:40 Opus（P50）：価格 0 の神託（作りかけ・偽の市場）では誰でも「清算できる」に見え、試算はゼロ割りで必ず失敗する
            if px[p[2]] == 0:
                self.s["skip_zero_price"] = self.s.get("skip_zero_price", 0) + 1
                continue
            borrowed = to_assets(bs, *self.mkt[m])
            wait = min(RETRY_SEC * 2 ** self.fails.get(k, 0), RETRY_MAX_SEC)
            if liquidatable(borrowed, coll, px[p[2]], p[4]) and now - self.tried.get(k, 0) > wait:
                self.tried[k] = now
                try:
                    self.fails[k] = 0 if self.handle(w, bs, coll, head) else self.fails.get(k, 0) + 1
                except Exception as e:  # noqa: BLE001
                    self.s["errors"] += 1
                    self.s["last_error"] = str(e)[:200]

    def simulate(self, w, bs, coll):
        p = self.params[w["market"]]
        mp = (p[0], p[1], p[2], p[3], p[4])
        override = dry_override() if MODE != "send" else None
        best = None
        for seized, shares in ((0, bs), (coll, 0)):
            for fee in FEES if p[0].lower() != p[1].lower() else (500,):
                data = liq_data(mp, w["user"], seized, shares, fee, 0)
                try:
                    ret = call(CONTRACT, data, frm=OWNER, override=override)
                except RuntimeError as e:
                    self.s["sim_revert"] += 1
                    # 12-15 22:40 Opus（P50）：Panic（0x4e487b71）は理由の番号（0x11 桁あふれ／0x12 ゼロ割り）まで残す
                    dat = str(e).split('"data": "')[1].split('"')[0] if '"data": "' in str(e) else ""
                    code = dat[:10] + ("/" + hex(int(dat[10:74], 16)) if dat.startswith("0x4e487b71") and len(dat) >= 74 else "")
                    kind = ("seize" if seized else "shares") + ":" + (code or str(e)[:60])
                    rk = self.s.setdefault("revert_by_kind", {})
                    rk[kind] = rk.get(kind, 0) + 1
                    continue
                profit = decode(["uint256"], ret)[0]
                usd = profit / 10 ** w["ldec"] * w["lpx"]
                if best is None or usd > best["profit_usd"]:
                    best = {"mp": mp, "seized": seized, "shares": shares, "fee": fee, "profit": profit,
                            "profit_usd": round(usd, 6)}
        return best

    def gas_quote(self):
        blk = rpc("eth_getBlockByNumber", ["latest", False])
        base = int(blk["baseFeePerGas"], 16)
        try:
            tip = int(rpc("eth_maxPriorityFeePerGas", []), 16)
        except RuntimeError:
            tip = 0
        return base, base * 2 + tip, tip

    def handle(self, w, bs, coll, head):
        self.s["candidates"] += 1
        best = self.simulate(w, bs, coll)
        ev = {"block": head, "user": w["user"], "market": w["market"], "t": time.time(), "mode": MODE}
        if best is None:
            log_event({"event": "sim_revert", **ev})
            return False
        self.s["sim_ok"] += 1
        base, max_fee, tip = self.gas_quote()
        eth = self.eth_usd or 3000.0
        if MODE != "send":
            cost = GAS_DRYRUN * max_fee / 1e18 * eth + L1_FEE_USD
            net = best["profit_usd"] - cost
            if net > 0:
                self.s["sim_positive"] += 1
                self.s["sim_best_net_usd"] = max(self.s["sim_best_net_usd"] or net, net)
            log_event({"event": "dryrun", **ev, "profit_usd": best["profit_usd"], "gas_cost_usd": round(cost, 6),
                       "net_usd": round(net, 6), "fee": best["fee"], "by": "seize" if best["seized"] else "shares"})
            return True
        self.send(best, ev, base, max_fee, tip, eth, w)
        return True

    def send(self, best, ev, base, max_fee, tip, eth, w):
        data0 = liq_data(best["mp"], w["user"], best["seized"], best["shares"], best["fee"], 0)
        est = int(rpc("eth_estimateGas", [{"from": OWNER, "to": CONTRACT, "data": "0x" + data0.hex()}]), 16)
        gas = min(int(est * 1.3), GAS_LIMIT_MAX)
        cost = gas * max_fee / 1e18 * eth + L1_FEE_USD           # 上限（実際は base fee 分だけ、もっと安い）
        net = best["profit_usd"] - cost
        ev = {**ev, "profit_usd": best["profit_usd"], "gas": gas, "gas_cost_cap_usd": round(cost, 6), "net_usd": round(net, 6)}
        if net < SAFETY_USD:
            self.s["skipped"] += 1
            log_event({"event": "skip_unprofitable", **ev})
            return
        self.s["sim_positive"] += 1
        why = preflight(cost, self.limits, self.ledger, CHAIN, max_fee, base)
        if why:
            self.s["skipped"] += 1
            log_event({"event": "skip_" + why, **ev})
            return
        need = int((cost + SAFETY_USD) / max(w["lpx"], 1e-12) * 10 ** w["ldec"]) + 1
        min_profit = max(best["profit"] * 8 // 10, need)
        data = liq_data(best["mp"], w["user"], best["seized"], best["shares"], best["fee"], min_profit)
        nonce = int(rpc("eth_getTransactionCount", [OWNER, "pending"]), 16)
        tx = {"chainId": CHAIN_ID, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee, "gas": gas,
              "to": CONTRACT, "value": 0, "data": "0x" + data.hex()}
        h = rpc("eth_sendRawTransaction", [sign_tx(tx, self.signer)])
        self.s["sent"] += 1
        log_event({"event": "sent", **ev, "tx": h, "min_profit": min_profit})
        rec = None
        for _ in range(60):
            time.sleep(1)
            try:
                rec = rpc("eth_getTransactionReceipt", [h])
            except RuntimeError:
                rec = None
            if rec:
                break
        if not rec:
            self.ledger.add(loss_usd=cost)
            log_event({"event": "no_receipt", "tx": h, "loss_assumed_usd": cost})
            return
        fee_usd = int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice", hex(max_fee)), 16) / 1e18 * eth + L1_FEE_USD
        if rec["status"] == "0x1":
            self.s["landed"] += 1
            self.ledger.add(profit_usd=best["profit_usd"] - fee_usd)
            log_event({"event": "landed", "tx": h, "fee_usd": fee_usd, "profit_usd_est": best["profit_usd"]})
        else:
            self.s["reverted"] += 1
            self.ledger.add(loss_usd=fee_usd)
            log_event({"event": "reverted", "tx": h, "fee_usd": fee_usd})

    def check_logs(self, head):
        """誰かの清算と比べる：見張っていた借り手か（取りこぼしの測定、昇格基準の較正に使う）。"""
        if self.log_from is None:
            self.log_from = head
            return
        if head < self.log_from:
            return
        logs = rpc("eth_getLogs", [{"address": MORPHO, "topics": [T_LIQ], "fromBlock": hex(self.log_from), "toBlock": hex(head)}], 15)
        self.log_from = head + 1
        for lg in logs:
            self.s["liqs_seen"] += 1
            key = "0x" + lg["topics"][3][-40:].lower() + ":" + lg["topics"][1].lower()
            hit = key in self.watch
            self.s["liqs_watched" if hit else "liqs_unwatched"] += 1
            log_event({"event": "liq_by_other", "block": int(lg["blockNumber"], 16), "key": key, "watched": hit,
                       "we_tried": key in self.tried, "liquidator": "0x" + lg["topics"][2][-40:], "tx": lg["transactionHash"]})

    def save(self):
        self.s["updated"] = int(time.time())
        self.s["mode"] = MODE
        self.s["loss_today_usd"] = self.ledger.loss_today()
        (HERE / f"stats_{MODE}.json").write_text(json.dumps(self.s, indent=1))

    def run(self):
        last_save = 0
        while True:
            now = time.time()
            try:
                if now - self.last_watch > WATCH_SEC:
                    self.refresh_watch()
                    self.last_watch = now
                    self.last_snap = 0
                if now - self.last_snap > SNAP_SEC and self.watch:
                    self.snapshot()
                    self.last_snap = now
                head = int(rpc("eth_blockNumber", []), 16)
                if self.last_head is None or head > self.last_head:
                    self.last_head = head
                    self.s["blocks"] += 1
                    if self.snap:
                        self.on_block(head)
                if now - self.last_logs > 30:
                    self.check_logs(head)
                    self.last_logs = now
            except Exception as e:  # noqa: BLE001
                self.s["errors"] += 1
                self.s["last_error"] = str(e)[:200]
                time.sleep(1)
            if now - last_save > 30:
                self.save()
                last_save = now
            time.sleep(HEAD_POLL_SEC)


def main():
    limits = load_limits()
    ledger = Ledger(HERE / "ledger.json")
    signer = None
    if MODE == "send":
        if not CONTRACT:
            raise SystemExit("CONTRACT_BASE が無い（オーナーがデプロイして環境ファイルに書く）")
        signer = KmsSigner(os.environ["KMS_KEY_ID"], OWNER)
    Bot(limits, ledger, signer).run()


if __name__ == "__main__":
    main()
