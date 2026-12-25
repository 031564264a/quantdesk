"""EVM のアビトラの列挙で残っていた穴をふさぐ。読むだけ（署名・送信・デプロイのコードは無い）。出力は data/coverage/evm_gaps.json。

part1 … 一度も列挙できていないチェーン（enum_scan で cannot_scan、factory_scan で no_multicall / error）。
        アドレスなしの eth_getLogs を使わずに池を数える：
        (a) 工場の関数を読む（Multicall3 が無ければ JSON-RPC のまとめ送り、それも無ければ 1 件ずつ）
        (b) ほかの Multicall（チェーン独自の番地・Multicall2）があるか確かめる
        (c) 工場の番地を指定した eth_getLogs が、接続先ごとにどの幅まで通るかを試す
        (d) 工場の候補が無いチェーンは、直近のブロックの受領書（eth_getBlockReceipts）から池→工場を探す
part2 … まだ数えていない池の型：Uniswap v4・Curve・Balancer v2/v3・Solidly（stable）・Trader Joe LB・Maverick v2・DODO v2。
        公式の番地 → 列挙 → 池ごとの試算（公式の Quoter や池の見積もり関数を eth_call）→ 同じ組の池（v2/v3 を含む）と組にする。
part3 … 接続先が eth_call の上書き（state override）を断ったために sim_unsupported になった組を、
        ほかの接続先でやり直す。だめなら上書きの要らない試算（下の check_plain）で判定する。

判定：can は「同じ組に、両方向の試算が通った池が 2 つ以上」だけ。試算の答えが取れないものは undetermined。
自分で置いた線は「残高が 0 でない」だけ。時間の上限で読めなかった分は unexamined に数える。

使い方：python coverage/evm_gaps.py [all|part1|part2|part3] [1 つの part の秒（既定 1500）]
"""
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from eth_abi import decode, encode

from common import Evm, RpcError, UA, addr_word, ev, load, now, pad_addr, pad_int, save, sel, topic, try_call, word
import enum_scan as E

OUTFILE = "evm_gaps.json"
MC3 = E.MC3
MC2 = "0x5BA1e12693Dc8F9c48aAD8770482f4739bEeD696"
ZERO = "0x" + "0" * 40
EEEE = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
RANDOM = "0x00000000000000000000000000000000c0ffee05"      # 試算の送り主（何も持たない番地）
FEES = (100, 500, 2500, 3000, 10000)
LOCK = threading.Lock()
ONLY = set()          # 試し用：チェーンをしぼる（4 番目の引数。空なら全部）

# チェーン独自の Multicall3 の番地（出典：viem のチェーン定義。各チェーンの公式ドキュメントの番地を載せている）
MC_ALT = {
    "eip155:50": ("0x0B1795ccA8E4eC4df02346a082df54D437F8D9aF", "https://github.com/wevm/viem/blob/main/src/chains/definitions/xdc.ts"),
    "eip155:5031": ("0x5e44F178E8cF9B2F5409B6f18ce936aB817C5a11", "https://github.com/wevm/viem/blob/main/src/chains/definitions/somnia.ts"),
}
SRC_MC3 = "https://github.com/mds1/multicall3/blob/main/deployments.json"

# ---------- part2 の公式の番地 ----------
SRC = {
    "uniswap_v4": "https://docs.uniswap.org/contracts/v4/deployments",
    "curve": "https://docs.curve.finance/developer/integration/address-provider",
    "balancer": "https://github.com/balancer/balancer-deployments/tree/master/addresses",
    "solidly_aero": "https://github.com/aerodrome-finance/contracts#deployment",
    "solidly_velo": "https://github.com/velodrome-finance/contracts#deployment",
    "solidly_other": "DefiLlama-Adapters の DEX の番地（data/coverage/github_dex_roots.json）を、契約の関数（stable()・getAmountOut）で確かめた",
    "lb": "https://github.com/lfj-gg/joe-v2/blob/main/script/config/deployments.json（公式ドキュメント developers.lfj.gg は Cloudflare の確認画面で読めない）",
    "maverick_v2": "https://docs.mav.xyz/technical-reference/contract-addresses/v2-contract-addresses",
    "dodo_v2": "https://github.com/DODOEX/contractV2/tree/main/config",
}
WNATIVE = {"eip155:1": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "eip155:8453": "0x4200000000000000000000000000000000000006",
           "eip155:42161": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "eip155:56": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
           "eip155:137": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270", "eip155:10": "0x4200000000000000000000000000000000000006",
           "eip155:43114": "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"}
V4 = {   # PoolManager, Quoter, StateView（docs.uniswap.org/contracts/v4/deployments を 2026-12-24 に読んだ値）
    "eip155:1": ("0x000000000004444c5dc75cB358380D2e3dE08A90", "0x99bd42B2B22e531f283b7F8a86dFf631EB16A9D1", "0x7ffe42c4a5deea5b0fec41c94c136cf115597227"),
    "eip155:10": ("0x9a13f98cb987694c9f086b1f5eb990eea8264ec3", "0xd673F731EDFe5AaF1bDa7FD43D13Bbb5150B87Ca", "0xc18a3169788f4f75a170290584eca6395c75ecdb"),
    "eip155:8453": ("0x498581ff718922c3f8e6a244956af099b2652b2b", "0xE1A6C5803e3c44368b171BD680c7D32dfc92CA47", "0xa3c0c9b65bad0b08107aa264b0f3db444b867a71"),
    "eip155:42161": ("0x360e68faccca8ca495c1b759fd9eee466db9fb32", "0x8928074CA1b241D8Ec02815881c1Af11E8bC5219", "0x76fd297e2d437cd7f76d50f01afe6160f86e9990"),
    "eip155:137": ("0x67366782805870060151383f4bbff9dab53e5cd6", "0x31AB0Dea31FC0ad5A54F03cD59C896eCD067447B", "0x5ea1bd7974c8a611cbab0bdcafcb1d9cc9b3ba5a"),
    "eip155:43114": ("0x06380c0e0912312b5150364b9dc4542ba0dbbc85", "0xf27e532878B622d6b916F524E8711880107D4eF0", "0xc3c9e198c735a4b97e3e683f391ccbdd60b69286"),
    "eip155:56": ("0x28e2ea090877bf75740558f6bfb36a5ffee9e9df", "0x95C086d7fE28AdD842ee220fef225a777474d781", "0xd13dd3d6e93f276fafc9db9e6bb47c1180aee0c4"),
}
CURVE_AP = ("0x5ffe7FB82894076ECB99A30D6A32e969e6e35E98", "0x0000000022D53366457F9d5E68Ec105046FC4383")   # 新・旧の AddressProvider
BAL_V2 = "0xBA12222222228d8Ba445958a75a0704d566BF2C8"
BAL_V3 = "0xbA1333333333a1BA1108E8412f11850A5C319bA9"
BAL_V3_ROUTER = {"eip155:1": "0xAE563E3f8219521950555F5962419C8919758Ea2", "eip155:8453": "0x3f170631ed9821Ca51A59D996aB095162438DC10",
                 "eip155:42161": "0xEAedc32a51c510d35ebC11088fD5fF2b47aACF2E", "eip155:10": "0xe2fa4e1d17725e72dcdAfe943Ecf45dF4B9E285b",
                 "eip155:43114": "0xF39CA6ede9BF7820a952b52f3c94af526bAB9015"}
SOLIDLY = {"eip155:8453": [("0x420DD381b31aEf6683db6B902084cB0FFECe40Da", "solidly_aero")],
           "eip155:10": [("0xF1046053aa5682b4F9a81b5481394DA16BE5FF5a", "solidly_velo")]}
LB_FACTORIES = ("0x8e42f2F4101563bF679975178e880FD87d3eFd4e", "0xb43120c4745967fa9b93E79C149E66B0f2D6Fe0c")   # v2.1・v2.2（番地はチェーン共通。コードの有無を確かめて使う）
MAV = ("0x0A7e848Aca42d879EF06507Fca0E7b33A0a63c1e", "0xb40AfdB85a07f37aE217E7D6462e609900dD8D7A")          # Factory・Quoter（Ethereum・Base・Arbitrum・BNB）
MAV_CHAINS = ("eip155:1", "eip155:8453", "eip155:42161", "eip155:56")
DODO = {   # DVMFactory・DSPFactory・DPPFactory（DODOEX/contractV2 の config/<chain>-config.js）
    "eip155:1": ("0x72d220cE168C4f361dD4deE5D826a01AD8598f6C", "0x6fdDB76c93299D985f4d3FC7ac468F9A168577A4", "0x5336edE8F971339F6c0e304c66ba16F1296A2Fbe"),
    "eip155:42161": ("0xDa4c4411c55B0785e501332354A036c04833B72b", "0xC8fE2440744dcd733246a4dB14093664DEFD5A53", "0xa6Cf3d163358aF376ec5e8B7Cc5e102a05FdE63D"),
    "eip155:43114": ("0xfF133A6D335b50bDAa6612D19E1352B049A8aE6a", "0x2b0d94Eb7A63B8a2909dE1CB3951ecF7Ae76D2fE", "0xb7865a5ceE051d35B09A48b624D7057d3362655a"),
    "eip155:8453": ("0x0226fCE8c969604C3A0AD19c37d1FAFac73e13c2", "0x200D866Edf41070DE251Ef92715a6Ea825A5Eb80", "0xc0F9553Df63De5a97Fe64422c8578D0657C360f7"),
    "eip155:56": ("0x790B4A80Fb1094589A3c0eFC8740aA9b0C1733fB", "0x0fb9815938Ad069Bf90E14FE6C596c514BEDe767", "0xd9CAc3D964327e47399aebd8e1e6dCC4c251DaAE"),
    "eip155:137": ("0x79887f65f83bdf15Bcc8736b5e5BcDB48fb8fE13", "0x43C49f8DD240e1545F147211Ec9f917376Ac1e87", "0xd24153244066F0afA9415563bFC7Ba248bfB7a51"),
    "eip155:10": ("0x2B800DC6270726F7E2266cE8cD5A3F8436fe0B40", "0x1f83858cD6d0ae7a08aB1FD977C06DABEcE6d711", "0xDb9C53F2cED34875685B607c97A61a65DA2F30a8"),
}
P2_CHAINS = ["eip155:1", "eip155:8453", "eip155:42161", "eip155:56", "eip155:137", "eip155:10", "eip155:43114"]
T_V4 = topic("Initialize(bytes32,address,address,uint24,int24,address,uint160,int24)")
T_BAL2 = topic("PoolRegistered(bytes32,address,uint8)")
T_BAL3 = topic("PoolInitialized(address)")
T_DVM, T_DSP, T_DPP = (topic(f"New{x}(address,address,address,address)") for x in ("DVM", "DSP", "DPP"))


def load_retry(name, default=None, tries=6):
    """ほかの仕事が書き換えている途中のファイルは、読めるまで待ってやり直す（書かない）。"""
    for i in range(tries):
        x = load(name, None)
        if x is not None:
            return x
        time.sleep(3 + 2 * i)
    return default


def fn(sig, types=(), args=()):
    return sel(sig) + (encode(list(types), list(args)).hex() if types else "")


def lower(a):
    return a.lower() if isinstance(a, str) else a


# ---------- まとめ読み ----------
class Reader:
    """1 チェーンの読み手。Multicall3（共通の番地・チェーン独自の番地）→ Multicall2 → JSON-RPC のまとめ送り → 1 件ずつ、の順に使えるものを選ぶ。"""

    def __init__(self, urls, key=None, timeout=20):
        self.urls, self.key = list(urls), key
        self.evm = Evm(urls, timeout=timeout)
        self.mode, self.mc, self.check = None, None, []
        self.deadline = None           # これを過ぎたら読まずに「接続の失敗」を返す（時間の上限を守る）

    def detect(self):
        alive = False
        cands = [("Multicall3", MC3, SRC_MC3)]
        if self.key in MC_ALT:
            cands.append(("Multicall3（チェーン独自の番地）", MC_ALT[self.key][0], MC_ALT[self.key][1]))
        cands.append(("Multicall2", MC2, "https://github.com/makerdao/multicall"))
        for name, a, src in cands:
            try:
                code = self.evm.call("eth_getCode", [a, "latest"])
                alive = True
                has = bool(code) and len(code) > 10
                err = None
            except Exception as e:  # noqa: BLE001
                has, err = None, str(e)[:100]
            self.check.append({"name": name, "address": a, "source": src, "has_code": has, "error": err})
            if has and self.mode is None:
                self.mode, self.mc = ("mc2" if name == "Multicall2" else "mc3"), a
                r = None
                for i in range(4):                                   # 実際に通るか（回数制限にかかることがあるので 4 回まで）
                    r = self.calls([(a, sel("getBlockNumber()"))])
                    if r and r[0][0] is True:
                        break
                    time.sleep(2 + 2 * i)
                if not r or r[0][0] is not True:
                    self.check[-1]["works"] = False
                    self.mode, self.mc = None, None
                else:
                    self.check[-1]["works"] = True
        if self.mode is None:
            try:
                bn = self.evm.call("eth_blockNumber", [])
                alive = alive or bool(bn)
            except Exception:  # noqa: BLE001
                pass
            if not alive:
                return None
            r = self._batch([(ZERO, "0x"), (ZERO, "0x")])
            self.mode = "batch" if r and all(x[0] is not None for x in r) else "single"
        return self.mode

    def _mc(self, part, depth=0):
        if self.deadline and time.time() > self.deadline:
            return [(None, None)] * len(part)
        calls = [(to, True, bytes.fromhex(d[2:])) for to, d in part]
        if self.mode == "mc3":
            data = "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [calls]).hex()
        else:
            data = sel("tryAggregate(bool,(address,bytes)[])") + encode(["bool", "(address,bytes)[]"], [False, [(c[0], c[2]) for c in calls]]).hex()
        r = None
        for i in range(2):
            try:
                r = self.evm.call("eth_call", [{"to": self.mc, "data": data}, "latest"])
                break
            except RpcError:
                time.sleep(0.4 * (i + 1))
        if not r or len(r) < 130:
            if len(part) > 8 and depth < 3:
                h = len(part) // 2
                return self._mc(part[:h], depth + 1) + self._mc(part[h:], depth + 1)
            return [(None, None)] * len(part)
        try:
            res = decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]
        except Exception:  # noqa: BLE001
            return [(None, None)] * len(part)
        return [(bool(ok), "0x" + b.hex()) for ok, b in res] + [(None, None)] * (len(part) - len(res))

    def _batch(self, part):
        body = [{"jsonrpc": "2.0", "id": i, "method": "eth_call", "params": [{"to": to, "data": d}, "latest"]} for i, (to, d) in enumerate(part)]
        for url in self.urls[:3]:
            try:
                j = requests.post(url, json=body, timeout=30, headers={"Content-Type": "application/json", **UA}).json()
                if not isinstance(j, list) or len(j) != len(part):
                    continue
                out = [(None, None)] * len(part)
                for x in j:
                    if isinstance(x.get("result"), str):
                        out[x["id"]] = (True, x["result"])
                    else:
                        m = str(x.get("error"))
                        out[x["id"]] = (False, m[:120]) if ("revert" in m.lower() or "execution" in m.lower()) else (None, m[:120])
                return out
            except Exception:  # noqa: BLE001
                continue
        return None

    def _single(self, part):
        def one(c):
            ok, r = try_call(self.evm, c[0], c[1])
            return (ok, r if ok is True else str(r)[:120])
        with ThreadPoolExecutor(6) as ex:
            return list(ex.map(one, part))

    def calls(self, calls, batch=250, threads=6):
        """calls=[(to, data)] → [(ok, 戻り値の hex)]。ok=True 成功／False 取り消し／None 接続の失敗。"""
        if not calls:
            return []
        if self.mode in ("mc3", "mc2"):
            parts = [calls[i:i + batch] for i in range(0, len(calls), batch)]
            f = self._mc
        elif self.mode == "batch":
            parts = [calls[i:i + 40] for i in range(0, len(calls), 40)]
            f = lambda p: [(None, None)] * len(p) if self.deadline and time.time() > self.deadline else (self._batch(p) or self._single(p))   # noqa: E731
        else:
            if self.deadline and time.time() > self.deadline:
                return [(None, None)] * len(calls)
            return self._single(calls)
        if len(parts) == 1:
            return f(parts[0])
        with ThreadPoolExecutor(threads) as ex:
            return [x for r in ex.map(f, parts) for x in r]


def w(res, i=0):
    """(ok, hex) の i 番目の語。取れなければ None。"""
    return word(res[1], i) if res and res[0] is True and res[1] and len(res[1]) >= 66 + 64 * i else None


def a_(res, i=0):
    v = w(res, i)
    return None if not v else "0x" + hex(v)[2:].rjust(40, "0")[-40:]


# ---------- 番地を指定した eth_getLogs ----------
LADDER = (None, 5_000_000, 1_000_000, 200_000, 50_000, 10_000, 2_000, 1_500, 1_000, 500, 100)


def _retry(e, method, params, n=3):
    for i in range(n):
        try:
            return e.call(method, params, tries=1)
        except Exception:  # noqa: BLE001
            if i == n - 1:
                raise
            time.sleep(1 + i)


def deploy_block(urls, addrs, latest):
    """契約が置かれたブロックを、過去のブロックの eth_getCode の二分探索で求める（古い状態を返す接続先が要る）。
    返り値 (いちばん古いブロック, 使った接続先)。どの接続先も古い状態を返さなければ (0, None)＝最初のブロックから読む。"""
    for url in urls[:5]:
        e = Evm([url], timeout=15)
        try:
            best = latest
            for a in addrs:
                if len(_retry(e, "eth_getCode", [a, hex(latest)]) or "") <= 10:
                    continue
                lo, hi = 0, latest
                while lo < hi:
                    mid = (lo + hi) // 2
                    if len(_retry(e, "eth_getCode", [a, hex(mid)]) or "") > 10:
                        hi = mid
                    else:
                        lo = mid + 1
                best = min(best, lo)
            return best, url
        except Exception:  # noqa: BLE001
            continue
    return 0, None


def log_spans(urls, address, topics, deadline, old=None):
    """接続先ごとに、番地を指定した eth_getLogs が通る最大の幅を試す（接続先は同時に試す）。返り値 [{url, latest, span, error}]。
    old（古いブロックの番号）を渡すと、最新の区間だけでなく古い区間でも通る幅を採る（最新の数千ブロックしか返さない接続先があるため）。"""
    def one(url):
        e = Evm([url], timeout=20)
        row = {"url": url, "latest": None, "span": 0, "error": None}
        try:
            latest = row["latest"] = e.block_number()
        except Exception as x:  # noqa: BLE001
            row["error"] = str(x)[:120]
            return row
        for span in LADDER:
            if time.time() > deadline:
                break
            span = min(span or latest + 1, latest + 1)
            try:
                e.call("eth_getLogs", [{"address": address, "fromBlock": hex(latest + 1 - span), "toBlock": hex(latest), "topics": [topics]}], tries=1)
                if old is not None and span < latest + 1:
                    hi = min(latest, old + span - 1)
                    e.call("eth_getLogs", [{"address": address, "fromBlock": hex(max(0, hi - span + 1)), "toBlock": hex(hi), "topics": [topics]}], tries=1)
                row["span"], row["error"] = span, None
                break
            except Exception as x:  # noqa: BLE001
                row["error"] = str(x)[:120]
        return row
    with ThreadPoolExecutor(12) as ex:
        return list(ex.map(one, urls[:24]))


def keyless(u):
    """鍵らしいものが入った URL（長い英数字の並び・apikey・demo）は使わない。"""
    if any(k in u.lower() for k in ("apikey", "api_key", "demo", "token=", "/private")):
        return False
    return not any(len(seg) >= 20 and any(ch.isdigit() for ch in seg) for seg in re.split(r"[/?=&]", u.split("://", 1)[-1])[1:])


def log_targets(spans, n=8):
    """古い区間でも通った接続先を、幅の広い順に n 個まで。返り値 [(url, 幅)]。"""
    ok = sorted((r for r in spans if r["span"] >= 500), key=lambda r: -r["span"])
    if not ok:
        ok = sorted((r for r in spans if r["span"]), key=lambda r: -r["span"])
    return [(r["url"], r["span"]) for r in ok[:n]]


def best_urls(spans):
    """いちばん広い幅が通った接続先（同じ幅が複数あれば全部。publicnode・tenderly を先に）。返り値 (urls, 幅)。"""
    ok = [r for r in spans if r["span"]]
    if not ok:
        return [], 0
    top = max(r["span"] for r in ok)
    urls = [r["url"] for r in ok if r["span"] == top]
    urls.sort(key=lambda u: 0 if ("publicnode" in u or "tenderly" in u) else 1)
    return urls, top


def read_logs(url, span, address, topics, latest, deadline, max_logs=250_000, threads=6, lo_stop=0, targets=None):
    """lo_stop から最新までを小さな区間に切って列に並べ（新しい順）、接続先ごとの読み手が順に取って読む。
    幅は接続先ごとに試して通った値から始め、断られたら 4 分の 1 に、通って件数が少なければ 2 倍に変える。
    読めない区間は列に戻し、ほかの接続先に回す。返り値 (logs, 読めたブロック数, 読み残した区間の数, 回数)。"""
    if not targets:
        targets = [(u, span) for u in (url if isinstance(url, list) else [url])]
    import queue
    chunk = max(20_000, min(max(sp for _, sp in targets), 500_000))
    q, hi = queue.Queue(), latest
    while hi >= lo_stop:
        lo = max(lo_stop, hi - chunk + 1)
        q.put((lo, hi, 0))
        hi = lo - 1
    logs, lock, st, left = [], threading.Lock(), {"read": 0, "calls": 0}, []

    def walk(idx):
        u, span0 = targets[idx % len(targets)]
        e = Evm([u], timeout=30)
        sp, bad = span0, 0
        while time.time() < deadline and len(logs) < max_logs:
            if bad >= 3:                       # この接続先が続けて断った：少し休んでから続ける（回数制限のことが多い）
                time.sleep(6)
                bad, sp = 0, span0
            try:
                lo, hi, tries = q.get_nowait()
            except queue.Empty:
                return
            fails = 0
            while hi >= lo and time.time() < deadline and len(logs) < max_logs:
                a = max(lo, hi - sp + 1)
                try:
                    r = e.call("eth_getLogs", [{"address": address, "fromBlock": hex(a), "toBlock": hex(hi), "topics": [topics]}], tries=1)
                    with lock:
                        logs.extend(x for x in r if not x.get("removed"))
                        st["read"] += hi - a + 1
                        st["calls"] += 1
                    hi, fails, bad = a - 1, 0, 0
                    if len(r) < 2000:
                        sp = min(span0, sp * 2)
                except Exception as x:  # noqa: BLE001
                    with lock:
                        st["calls"] += 1
                    fails += 1
                    if any(k in str(x).lower() for k in ("429", "rate", "limit", "too many")) and "range" not in str(x).lower():
                        time.sleep(1.5 * fails)
                    elif sp > 100:
                        sp = max(100, sp // 4)
                    if fails >= 5:
                        break
            if hi >= lo:                       # 読み残し：ほかの読み手に回す（3 回まで）
                bad += 1
                if tries < 8 and time.time() < deadline and len(logs) < max_logs:
                    q.put((lo, hi, tries + 1))
                else:
                    with lock:
                        left.append((lo, hi))

    n = max(threads, 2 * len(targets))
    with ThreadPoolExecutor(n) as ex:
        list(ex.map(walk, range(n)))
    while not q.empty():
        left.append(q.get_nowait()[:2])
    return logs, st["read"], len(left), st["calls"]


# ---------- 上書きの要らない試算（part1・part3） ----------
def _revert_text(evm, frm, to, data):
    """eth_call を投げ、(取り消しの文, 生の文)。取り消されなければ ("", None)。接続の失敗は (None, 文)。"""
    try:
        evm.call("eth_call", [{"from": frm, "to": to, "data": data}, "latest"], tries=2)
        return "", None
    except RpcError as e:
        s = str(e)
        hx = re.search(r"0x08c379a0([0-9a-fA-F]{128,})", s)
        if hx:
            try:
                return decode(["string"], bytes.fromhex(hx.group(1)))[0], s[:160]
            except Exception:  # noqa: BLE001
                pass
        if "revert" in s.lower() or "execution" in s.lower() or '"code": 3' in s:
            return s, s[:160]
        return None, s[:160]


def check_plain(evm, p, callers=()):
    """state override を使わない swap の試算。池の swap を本当に呼び、池がトークンを送り出したあとの「入金の確認」で止まることを確かめる。
    v2 型：受け取り先を何も持たない番地・呼び戻しなしで呼ぶ → 池は出金してから INSUFFICIENT_INPUT_AMOUNT（か K）で取り消す。
    v3 型：呼び戻しを黙って受ける既存の契約（ラップした native など）を送り主にする → 池は計算と出金のあと IIA で取り消す。
    返り値 (True/False/None, 理由)。None＝判定がつかない。"""
    a = p["pool"]
    if p["kind"] in ("v3", "algebra"):
        ok, s = try_call(evm, a, sel("slot0()" if p["kind"] == "v3" else "globalState()"))
        ok2, l = try_call(evm, a, sel("liquidity()"))
        if ok is not True or ok2 is not True or not word(s, 0):
            return (None if ok is None or ok2 is None else False), "価格を読めない"
        L, sp = word(l, 0) or 0, word(s, 0) / 2 ** 96
        if not L:
            return False, "今の価格帯に流動性が無い"
        from arb_scan import MIN_SQRT, MAX_SQRT
        res = []
        for z, r in ((True, L / sp), (False, L * sp)):
            data = sel("swap(address,bool,int256,uint160,bytes)") + pad_addr(RANDOM) + pad_int(1 if z else 0) + pad_int(max(1000, int(r * 1e-4))) + \
                pad_int(MIN_SQRT if z else MAX_SQRT) + pad_int(160) + pad_int(0)
            got = None
            for frm in callers:
                txt, raw = _revert_text(evm, frm, a, data)
                if txt is None:
                    got = (None, "接続の失敗：" + str(raw))
                    continue
                if "IIA" in txt or "insufficient input" in txt.lower():
                    got = (True, None)
                    break
                if txt.strip() in ("SPL", "LOK", "AS", "TF", "T"):
                    got = (False, "池が取り消した：" + txt)
                    break
                got = (None, "送り主が呼び戻しを受けられない：" + str(txt)[:60])
            res.append(got or (None, "呼び戻しを受けられる送り主が無い"))
        if all(r[0] is True for r in res):
            return True, None
        bad = next(r for r in res if r[0] is not True)
        return bad
    ok, r = try_call(evm, a, sel("getReserves()"))
    if ok is not True or word(r, 1) is None:
        return (None if ok is None else False), "残高を読めない"
    r0, r1 = word(r, 0), word(r, 1)
    if not r0 or not r1:
        return False, "残高が無い"
    res = []
    for z, rr in ((True, r0), (False, r1)):
        out = max(1, rr // 10000)
        data = sel("swap(uint256,uint256,address,bytes)") + pad_int(out if z else 0) + pad_int(0 if z else out) + pad_addr(RANDOM) + pad_int(128) + pad_int(0)
        txt, raw = _revert_text(evm, RANDOM, a, data)
        if txt is None:
            res.append((None, "接続の失敗：" + str(raw)))
        elif "INSUFFICIENT_INPUT" in txt.upper() or txt.strip().endswith(": K") or txt.strip() in ("K", "IIA"):
            res.append((True, None))
        elif txt == "":
            res.append((False, "入金なしの swap が取り消されなかった"))
        elif any(k in txt.upper() for k in ("TRANSFER_FAILED", "LOCKED", "INSUFFICIENT_LIQUIDITY", "INSUFFICIENT_OUTPUT", "INVALID_TO", "PAUSED", "FORBIDDEN")):
            res.append((False, "池が出金の前後で取り消した：" + txt[:60]))
        else:
            res.append((None, "取り消しの理由が読めない：" + txt[:60]))
    if all(x[0] is True for x in res):
        return True, None
    return next(x for x in res if x[0] is not True)


def check_any(urls, p, callers):
    """池 1 つを判定する。①接続先を 1 つずつ変えて上書きつきの試算（enum_scan.pool_check）②上書きなしの試算。p に ok・method・error を書く。"""
    last = None
    for url in urls[:3]:
        q = dict(p)
        try:
            E.pool_check(Evm([url], timeout=15), q, "latest")
        except Exception as e:  # noqa: BLE001
            q["ok"], q["error"] = None, str(e)[:80]
        if q.get("ok") is True:
            p["ok"], p["method"], p["error"] = True, "state override の試算（" + url + "）", None
            return
        if q.get("ok") is False and "対応していない" in str(q.get("error") or ""):
            q["ok"] = None
        if q.get("ok") is False and not str(q.get("error") or "").startswith(("RpcError", "ConnectionError", "{")):
            last = (False, q.get("error"), url)
        elif last is None:
            last = (None, q.get("error"), url)
    try:
        ok, why = check_plain(Evm(urls, timeout=15), p, callers)
    except Exception as e:  # noqa: BLE001
        ok, why = None, str(e)[:80]
    if ok is True:
        p["ok"], p["method"], p["error"] = True, "上書きなしの試算（出金のあとの入金の確認で止まる）", None
    elif ok is False:
        p["ok"], p["method"], p["error"] = False, "上書きなしの試算", why
    elif last and last[0] is False:
        p["ok"], p["method"], p["error"] = False, "state override の試算（" + last[2] + "）", last[1]
    else:
        p["ok"], p["method"], p["error"] = None, None, why or (last and last[1])


def pools_from_logs(logs):
    pools = {}
    for lg in logs:
        t0, tp, d = lg["topics"][0], lg["topics"], lg["data"]
        if len(tp) < 3:
            continue
        kind, pool = {E.P_V2: ("v2", addr_word(d, 0)), E.P_V3: ("v3", addr_word(d, 1)), E.P_SOLID: ("solidly", addr_word(d, 1)),
                      E.P_ALG: ("algebra", addr_word(d, 0))}.get(t0, (None, None))
        if not pool or int(pool, 16) == 0:
            continue
        pools[pool.lower()] = {"pool": pool.lower(), "kind": kind, "factory": lg["address"].lower(), "t0": "0x" + tp[1][-40:], "t1": "0x" + tp[2][-40:]}
    return pools


def judge_groups(key, urls, pools, dl, only_unsupported=False, evm=None):
    """同じ組の池が 2 つ以上ある組を判定する。返り値＝数と pairs。"""
    groups, freq = {}, {}
    for p in pools.values():
        groups.setdefault(tuple(sorted((p["t0"], p["t1"]))), []).append(p)
        for t in (p["t0"], p["t1"]):
            freq[t] = freq.get(t, 0) + 1
    cands = sorted(((k, g) for k, g in groups.items() if len(g) >= 2), key=lambda kg: -(freq[kg[0][0]] + freq[kg[0][1]]))
    callers = [t for t, _ in sorted(freq.items(), key=lambda x: -x[1])[:8]]
    res = {"pools_total": len(pools), "pairs_total": len(groups), "candidates": len(cands), "examined": 0, "can": 0, "cannot": 0,
           "undetermined": 0, "unexamined": 0, "pairs": []}
    if only_unsupported:
        res["retried"] = 0

    def do(item):
        (ta, tb), g = item
        if time.time() > dl:
            return None
        if only_unsupported:            # まず元の判定（上書きつき・いつもの接続先）をやり直し、sim_unsupported になる組だけ残す
            okn, unsup = 0, 0
            for p in g[:8]:
                if okn >= 2:
                    break
                try:
                    E.pool_check(evm, p, "latest")
                except Exception as e:  # noqa: BLE001
                    p["ok"], p["error"] = False, str(e)[:80]
                okn += p["ok"] is True
                unsup += p["ok"] is None
            if okn >= 2 or not unsup:
                return "skip"
        done = []
        for p in g[:8]:
            if sum(1 for q in done if q["ok"] is True) >= 2 or time.time() > dl:
                break
            if not (only_unsupported and p.get("ok") is True):
                check_any(urls, p, list(dict.fromkeys(callers + [p["t0"], p["t1"]])))
            else:
                p["method"] = "state override の試算（元の判定）"
            done.append(p)
        okn = sum(1 for q in done if q["ok"] is True)
        und = sum(1 for q in done if q["ok"] is None)
        if okn >= 2:
            st, why = "can", "両方向の試算が通った池が 2 つ以上"
        elif okn + und >= 2:
            st, why = "undetermined", "試算の答えが取れない池がある：" + str(next(q.get("error") for q in done if q["ok"] is None))[:80]
        else:
            st, why = "cannot", "試算が通る池が 2 つ無い：" + str(next((q.get("error") for q in done if q["ok"] is False), ""))[:80]
        return {"id": f"{key}:{ta}-{tb}", "tokens": [ta, tb], "status": st, "reason": why,
                "pools": [{k: q.get(k) for k in ("pool", "kind", "factory", "ok", "method", "error")} for q in done]}

    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(do, cands))
    for r in out:
        if r is None:
            res["unexamined"] += 1
        elif r == "skip":
            continue
        else:
            res["examined"] += 1
            res[r["status"]] += 1
            res["pairs"].append(r)
    if only_unsupported:
        res["retried"] = res["examined"]
        res["candidates_all"] = res.pop("candidates")
    return res


# =====================================================================
# part1：一度も列挙できていないチェーン
# =====================================================================
SWAP_T = [topic("Swap(address,uint256,uint256,uint256,uint256,address)"), topic("Swap(address,address,int256,int256,uint160,uint128,int24)"),
          topic("Sync(uint112,uint112)"), E.P_V2, E.P_V3, E.P_SOLID, E.P_ALG]


def discover_recent(rd, latest, dl, nblocks=200):
    """工場の候補が無いチェーン：直近のブロックの受領書を読み、Swap・Sync・池を作った記録を出した契約 → factory() で工場を探す。"""
    emit, read, method, err = set(), 0, "eth_getBlockReceipts", None
    for b in range(latest, max(0, latest - nblocks), -1):
        if time.time() > dl:
            break
        try:
            rc = rd.evm.call("eth_getBlockReceipts", [hex(b)], tries=1)
        except Exception as e:  # noqa: BLE001
            err = str(e)[:100]
            break
        read += 1
        for r in rc or []:
            for lg in r.get("logs", []):
                if lg.get("topics") and lg["topics"][0] in SWAP_T:
                    emit.add(lg["address"].lower())
    facs = set()
    for a in list(emit)[:200]:
        ok, f = try_call(rd.evm, a, sel("factory()"))
        if ok is True and word(f, 0):
            facs.add(addr_word(f, 0).lower())
        else:
            facs.add(a)                # 工場そのものが出した記録（PairCreated など）
    return list(facs), {"method": method, "blocks_read": read, "blocks_wanted": nblocks, "emitters": len(emit), "factories": len(facs), "error": err}


def p1_chain(c, cn, cands, why, sec):
    key, dl = c["key"], time.time() + sec
    res = {"key": key, "name": c["name"], "why_listed": why, "checked_at": now(), "factory_candidates": len(cands), "evidence": []}
    urls = [h["url"] for h in cn.get("http_ok", [])]
    rd = Reader(urls, key)
    rd.deadline = dl + 30
    try:
        mode = rd.detect()
    except Exception as e:  # noqa: BLE001
        mode = None
        res["reason"] = str(e)[:120]
    res["multicall_check"], res["read_mode"] = rd.check, mode
    if not mode:
        res["state"] = "no_endpoint"
        res["reason"] = res.get("reason") or "今は公開の接続先が 1 つも答えない"
        res["arb"] = {"pools_total": 0, "candidates": 0, "examined": 0, "can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0, "pairs": []}
        return res
    res["evidence"].append(ev("conn_test", "eth_getCode（Multicall の番地）・JSON-RPC のまとめ送りの試し", {"mode": mode}))
    try:
        latest = rd.evm.block_number()
    except Exception as e:  # noqa: BLE001
        res["state"], res["reason"] = "no_endpoint", str(e)[:120]
        res["arb"] = {"pools_total": 0, "candidates": 0, "examined": 0, "can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0, "pairs": []}
        return res
    cands = list(dict.fromkeys(lower(a) for a in cands))
    if not cands:
        cands, res["recent_discovery"] = discover_recent(rd, latest, min(dl, time.time() + 90))
    ln = rd.calls([(a, sel("allPairsLength()")) for a in cands])
    v3t = rd.calls([(a, fn("feeAmountTickSpacing(uint24)", ["uint24"], [500])) for a in cands])
    v2f = [(a, w(x)) for a, x in zip(cands, ln) if x[1] and len(x[1]) == 66 and w(x)]
    v3f = [a for a, x, y in zip(cands, v3t, ln) if x[1] and len(x[1]) == 66 and w(x) and not w(y)]
    res.update(state="scanned", v2_factories=len(v2f), v3_factories=len(v3f), v2_pairs_total=sum(n for _, n in v2f))
    pools = {}
    # (c) 番地を指定した eth_getLogs の幅
    facs = [a for a, _ in sorted(v2f, key=lambda x: -x[1])] + v3f
    if facs:
        spans = log_spans(urls, facs[:20], E.POOL_T, min(dl, time.time() + 60))
        res["addr_logs_test"] = [{k: r[k] for k in ("url", "span", "latest", "error")} for r in spans]
        bu, bs = best_urls(spans)
        best = {"url": bu, "span": bs}
        if bs and (latest + 1) / bs <= 600:
            logs, read, gaps, calls = read_logs(bu, bs, facs[:20], E.POOL_T, latest, min(dl, time.time() + sec * 0.3))
            lp = pools_from_logs(logs)
            pools.update(lp)
            res["addr_logs"] = {"url": best["url"], "span": best["span"], "logs": len(logs), "pools": len(lp), "covered_frac": round(read / (latest + 1), 6),
                                "unread_ranges": gaps, "calls": calls}
            res["evidence"].append(ev("onchain_state", f"eth_getLogs（工場の番地つき）{best['url']}", res["addr_logs"]))
        else:
            res["addr_logs"] = {"skipped": "通る幅が狭く、最初のブロックまで 600 回を超える（工場の関数で数える）"}
    # (a) 工場の関数：小さい工場は全部、大きい工場は時間の許すところまで（工場を順番に回す）
    CH = 1500
    tasks, r = [], 0
    while True:
        row = [(f, r * CH, min(n, (r + 1) * CH)) for f, n in v2f if n > r * CH]
        if not row:
            break
        tasks += row
        r += 1
    read, t_a = 0, min(dl, time.time() + sec * 0.55)
    for f, lo, hi in tasks:
        if time.time() > t_a:
            break
        ps = rd.calls([(f, fn("allPairs(uint256)", ["uint256"], [i])) for i in range(lo, hi)])
        addrs = [a_(x) for x in ps if a_(x)]
        det = rd.calls([(a, sel(s)) for a in addrs for s in ("token0()", "token1()", "getReserves()")])
        for j, a in enumerate(addrs):
            x, y, rs = det[3 * j], det[3 * j + 1], det[3 * j + 2]
            read += 1
            if a_(x) and a_(y) and w(rs, 1) and w(rs, 0):
                pools[a] = {"pool": a, "kind": "v2", "factory": f, "t0": a_(x), "t1": a_(y)}
    res["v2_pairs_read"] = read
    res["v2_pairs_unread"] = res["v2_pairs_total"] - read
    freq = {}
    for p in pools.values():
        for t in (p["t0"], p["t1"]):
            freq[t] = freq.get(t, 0) + 1
    pairs = sorted({tuple(sorted((p["t0"], p["t1"]))) for p in pools.values()}, key=lambda k: -(freq[k[0]] + freq[k[1]]))[:3000]
    n3 = 0
    for f in v3f:
        if time.time() > dl:
            break
        rr = rd.calls([(f, fn("getPool(address,address,uint24)", ["address", "address", "uint24"], [a, b, fee])) for a, b in pairs for fee in FEES])
        k = 0
        for a, b in pairs:
            for fee in FEES:
                pa = a_(rr[k])
                k += 1
                if pa:
                    pools.setdefault(pa, {"pool": pa, "kind": "v3", "factory": f, "t0": a, "t1": b})
                    n3 += 1
    res["v3_pools_found"] = n3
    res["evidence"].append(ev("onchain_state", "工場の allPairsLength / allPairs(i) / getPool と、池の token0・token1・getReserves（" + mode + "）",
                              {"v2_read": read, "v3_found": n3}))
    res["arb"] = judge_groups(key, urls, pools, dl + 90)
    res["evidence"].append(ev("simulation", "池の swap の eth_call（上書きつき。断られたら上書きなしの試算）"))
    res["rpc_calls"] = rd.evm.calls
    return res


def part1(sec):
    chains, conn = load("chains.json", {}), load("conn.json", {})
    en, fs = load_retry("enum_scan.json", {}), load("factory_scan.json", {})
    roots = {}
    for name, qs in (("github_dex_roots.json", None), ("explorer_roots.json", ("UniswapV2Factory", "UniswapV3Factory", "PancakeFactory", "AlgebraFactory", "PairFactory"))):
        for k, v in (load(name, {}) or {}).items():
            roots.setdefault(k, [])
            roots[k] += [x["address"] for x in v.get("roots", []) if qs is None or x.get("query") in qs]
    for k, r in en.items():
        for pr in (r.get("arb") or {}).get("pairs", []):
            roots.setdefault(k, [])
            roots[k] += [q["factory"] for q in pr["pools"] if q.get("factory")]
    todo = {}
    for k, r in en.items():
        if r.get("state") == "cannot_scan":
            todo[k] = "enum_scan：アドレスなしの eth_getLogs が通らない"
    for k, r in fs.items():
        if r.get("state") in ("no_multicall", "error"):
            todo[k] = (todo.get(k, "") + " / " if k in todo else "") + f"factory_scan：{r.get('state')}"
    out = {"at": now(), "chains": {}}
    jobs = [(chains.get(k, {"key": k, "name": k}), conn.get(k, {}), roots.get(k, []), why) for k, why in todo.items() if not ONLY or k in ONLY]
    print("part1 chains", len(jobs), flush=True)
    with ThreadPoolExecutor(30) as ex:
        for r in ex.map(lambda j: _safe(p1_chain, j[0], j[1], j[2], j[3], sec * 0.8), jobs):
            out["chains"][r["key"]] = r
            a = r.get("arb", {})
            print(f"  p1 {r['key']} {r.get('name')}: {r.get('state')} mode={r.get('read_mode')} v2 {r.get('v2_pairs_read')}/{r.get('v2_pairs_total')} "
                  f"v3 {r.get('v3_pools_found')} 候補 {a.get('candidates')} can {a.get('can')} cannot {a.get('cannot')} und {a.get('undetermined')} unex {a.get('unexamined')}", flush=True)
    cs = out["chains"].values()
    out["summary"] = {"chains_attempted": len(out["chains"]), "chains_scanned": sum(1 for r in cs if r.get("state") == "scanned"),
                      "chains_no_endpoint": sum(1 for r in cs if r.get("state") == "no_endpoint"),
                      "chains_with_factory": sum(1 for r in cs if (r.get("v2_factories") or 0) + (r.get("v3_factories") or 0) > 0),
                      "read_mode": {m: sum(1 for r in cs if r.get("read_mode") == m) for m in ("mc3", "mc2", "batch", "single")},
                      "v2_pairs_total": sum(r.get("v2_pairs_total") or 0 for r in cs), "v2_pairs_read": sum(r.get("v2_pairs_read") or 0 for r in cs),
                      "v2_pairs_unread": sum(r.get("v2_pairs_unread") or 0 for r in cs),
                      **{k: sum(r["arb"].get(k, 0) for r in cs if r.get("arb")) for k in ("pools_total", "candidates", "examined", "can", "cannot", "undetermined", "unexamined")}}
    return out


def _safe(f, c, *a):
    try:
        return f(c, *a)
    except Exception as e:  # noqa: BLE001
        return {"key": c["key"], "name": c.get("name"), "state": "error", "reason": f"{type(e).__name__}: {str(e)[:160]}", "checked_at": now(),
                "arb": {"pools_total": 0, "candidates": 0, "examined": 0, "can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0, "pairs": []}}


# =====================================================================
# part2：まだ数えていない池の型
# =====================================================================
KNOWN_ERR = {sel(x)[2:]: x for x in ("VaultPaused()", "PoolPaused(address)", "TradeAmountTooSmall()", "PoolNotInitialized(address)", "QueriesDisabled()",
                                     "QueriesDisabledPermanently()", "PoolInRecoveryMode(address)", "NotStaticCall()", "PoolNotInitialized()",
                                     "UnexpectedRevertBytes(bytes)", "NotEnoughLiquidity(bytes32)", "HookNotImplemented()", "LBPair__OutOfLiquidity()")}


def why_of(part):
    """試算が取り消されたときの理由（Error(string) の文か、分かっているエラーの名前か、先頭 4 バイト）。"""
    for ok, h in part:
        if ok is False and h and len(h) >= 10:
            if h.startswith("0x08c379a0"):
                try:
                    return decode(["string"], bytes.fromhex(h[10:]))[0][:60]
                except Exception:  # noqa: BLE001
                    pass
            return KNOWN_ERR.get(h[2:10], "エラー " + h[:10])
    return None


def norm(key, t):
    t = t.lower()
    return WNATIVE[key] if t in (ZERO, EEEE) else t


def xp(typ, pool, tokens, bals, **kw):
    return {"type": typ, "pool": pool, "raw": [t.lower() for t in tokens], "bals": list(bals), **kw}


def enum_curve(key, rd, dl, info):
    regs = {}
    r = rd.calls([(CURVE_AP[0], sel("ids()")), (CURVE_AP[1], sel("max_id()"))])
    ids = []
    if r[0][0] is True and len(r[0][1]) > 130:
        try:
            ids = list(decode(["uint256[]"], bytes.fromhex(r[0][1][2:]))[0])
        except Exception:  # noqa: BLE001
            ids = []
    calls = [(CURVE_AP[0], fn("get_address(uint256)", ["uint256"], [i])) for i in ids]
    calls += [(CURVE_AP[1], fn("get_address(uint256)", ["uint256"], [i])) for i in range((w(r[1]) or -1) + 1)]
    cand = list(dict.fromkeys(a_(x) for x in rd.calls(calls) if a_(x)))
    pc = rd.calls([(a, sel("pool_count()")) for a in cand])
    for a, x in zip(cand, pc):
        if x[1] and len(x[1]) == 66 and w(x):
            regs[a] = w(x)
    info.update(address_provider_ids=len(ids), registries={a: n for a, n in regs.items()})
    pl = rd.calls([(a, fn("pool_list(uint256)", ["uint256"], [i])) for a, n in regs.items() for i in range(n)])
    pools = list(dict.fromkeys(a_(x) for x in pl if a_(x)))
    info["enumerated"] = len(pools)
    # coins / balances（古い池は int128、新しい池は uint256 の番号）
    sig = {"u": ("coins(uint256)", "balances(uint256)"), "i": ("coins(int128)", "balances(int128)")}
    cc = rd.calls([(p, sel(sig[m][0]) + pad_int(i)) for p in pools for m in "ui" for i in range(8)], batch=400)
    need, meta = [], []
    for j, p in enumerate(pools):
        best = None
        for mi, m in enumerate("ui"):
            coins = []
            for i in range(8):
                a = a_(cc[j * 16 + mi * 8 + i])
                if not a:
                    break
                coins.append(a)
            if len(coins) >= 2 and (best is None or len(coins) > len(best[1])):
                best = (m, coins)
        if best:
            meta.append((p, best[0], best[1]))
            need += [(p, sel(sig[best[0]][1]) + pad_int(i)) for i in range(len(best[1]))]
    bb = rd.calls(need, batch=400)
    out, k = [], 0
    for p, m, coins in meta:
        bals = [w(bb[k + i]) for i in range(len(coins))]
        k += len(coins)
        out.append(xp("curve", p, coins, [b or 0 for b in bals], idx=m))
    info["pools_read"] = len(out)
    return out


def sim_curve(x, i, j, amt):
    return [(x["pool"], fn("get_dy(int128,int128,uint256)", ["int128", "int128", "uint256"], [i, j, amt])),
            (x["pool"], fn("get_dy(uint256,uint256,uint256)", ["uint256", "uint256", "uint256"], [i, j, amt]))], \
        lambda rs: any(w(r) for r in rs)


def enum_lb(key, rd, dl, info):
    out, info["factories"] = [], {}
    n = rd.calls([(f, sel("getNumberOfLBPairs()")) for f in LB_FACTORIES])
    for f, x in zip(LB_FACTORIES, n):
        cnt = w(x) or 0
        info["factories"][f] = cnt
        ps = [a_(r) for r in rd.calls([(f, fn("getLBPairAtIndex(uint256)", ["uint256"], [i])) for i in range(cnt)]) if a_(r)]
        det = rd.calls([(p, sel(s)) for p in ps for s in ("getTokenX()", "getTokenY()", "getReserves()")])
        for k, p in enumerate(ps):
            tx, ty, rs = a_(det[3 * k]), a_(det[3 * k + 1]), det[3 * k + 2]
            if tx and ty:
                out.append(xp("lb", p, [tx, ty], [w(rs, 0) or 0, w(rs, 1) or 0], factory=f))
    info["enumerated"] = sum(info["factories"].values())
    info["pools_read"] = len(out)
    return out


def sim_lb(x, i, j, amt):
    return [(x["pool"], fn("getSwapOut(uint128,bool)", ["uint128", "bool"], [min(amt, 2 ** 127), i == 0]))], \
        lambda rs: bool(rs[0][0] is True and w(rs[0], 1) and w(rs[0], 0) == 0)


def enum_mav(key, rd, dl, info):
    if key not in MAV_CHAINS:
        info["skipped"] = "公式の一覧にこのチェーンが無い"
        return []
    f = MAV[0]
    pools, start = [], 0
    while time.time() < dl:
        r = rd.calls([(f, fn("lookup(uint256,uint256)", ["uint256", "uint256"], [start, start + 500]))])[0]
        if r[0] is not True or len(r[1]) < 130:
            break
        got = [lower(a) for a in decode(["address[]"], bytes.fromhex(r[1][2:]))[0]]
        pools += got
        if len(got) < 500:
            break
        start += 500
    info["enumerated"] = len(pools)
    det = rd.calls([(p, sel(s)) for p in pools for s in ("tokenA()", "tokenB()", "getState()")])
    out = []
    for k, p in enumerate(pools):
        ta, tb, st = a_(det[3 * k]), a_(det[3 * k + 1]), det[3 * k + 2]
        if ta and tb:
            out.append(xp("maverick_v2", p, [ta, tb], [w(st, 0) or 0, w(st, 1) or 0]))
    info["pools_read"] = len(out)
    return out


def sim_mav(x, i, j, amt):
    a_in = i == 0
    return [(MAV[1], fn("calculateSwap(address,uint128,bool,bool,int32)", ["address", "uint128", "bool", "bool", "int32"],
                        [x["pool"], min(amt, 2 ** 127), a_in, False, 2 ** 31 - 1 if a_in else -2 ** 31]))], \
        lambda rs: bool(rs[0][0] is True and w(rs[0], 1))


def solidly_factories(key, rd, roots, en_pairs, info):
    cands = [(a, s) for a, s in SOLIDLY.get(key, [])]
    extra = [q["factory"] for pr in en_pairs for q in pr["pools"] if q.get("kind") == "solidly" and q.get("factory")] + roots
    have = {lower(a) for a, _ in cands}
    extra = [a for a in dict.fromkeys(lower(x) for x in extra) if a not in have]
    r = rd.calls([(a, sel(s)) for a in extra for s in ("allPoolsLength()", "allPairsLength()")])
    probe = []
    for k, a in enumerate(extra):
        for m, s in ((0, "allPools(uint256)"), (1, "allPairs(uint256)")):
            x = r[2 * k + m]
            if x[1] and len(x[1]) == 66 and w(x):
                probe.append((a, s))
                break
    first = rd.calls([(a, sel(s) + pad_int(0)) for a, s in probe])
    st = rd.calls([(a_(x) or ZERO, sel("stable()")) for x in first])
    for (a, s), x, y in zip(probe, first, st):
        if a_(x) and y[0] is True and y[1] and len(y[1]) == 66:
            cands.append((a, "solidly_other"))
    info["factories_checked"] = len(extra) + len(SOLIDLY.get(key, []))
    return cands


def enum_solidly(key, rd, dl, info, roots, en_pairs):
    out, info["factories"] = [], {}
    for f, src in solidly_factories(key, rd, roots, en_pairs, info):
        if time.time() > dl:
            break
        r = rd.calls([(f, sel("allPoolsLength()")), (f, sel("allPairsLength()"))])
        getter, n = ("allPools(uint256)", w(r[0])) if w(r[0]) else ("allPairs(uint256)", w(r[1]) or 0)
        cap = min(n, 40000)
        ps = [a_(x) for x in rd.calls([(f, sel(getter) + pad_int(i)) for i in range(cap)], batch=400) if a_(x)]
        stb = rd.calls([(p, sel("stable()")) for p in ps], batch=400)
        sp = [p for p, x in zip(ps, stb) if w(x) == 1]
        det = rd.calls([(p, sel(s)) for p in sp for s in ("token0()", "token1()", "getReserves()")], batch=400)
        for k, p in enumerate(sp):
            t0, t1, rs = a_(det[3 * k]), a_(det[3 * k + 1]), det[3 * k + 2]
            if t0 and t1:
                out.append(xp("solidly_stable", p, [t0, t1], [w(rs, 0) or 0, w(rs, 1) or 0], factory=f))
        info["factories"][f] = {"source": SRC[src], "pools": n, "read": len(ps), "unread": n - len(ps), "stable": len(sp)}
    info["enumerated"] = sum(v["pools"] for v in info["factories"].values())
    info["unread"] = sum(v["unread"] for v in info["factories"].values())
    info["pools_read"] = len(out)
    return out


def sim_solidly(x, i, j, amt):
    return [(x["pool"], fn("getAmountOut(uint256,address)", ["uint256", "address"], [amt, x["raw"][i]]))], lambda rs: bool(w(rs[0]))


def enum_logs(key, rd, urls, dl, info, extra=()):
    """番地つきの eth_getLogs で読む。まばらな記録（Balancer v2 の PoolRegistered・v3 の PoolInitialized・DODO の NewDVM/DSP/DPP）と、
    数の多い記録（Uniswap v4 の Initialize）を分けて、それぞれ通る幅を試してから、最新から古いほうへ読む。"""
    out = []
    t0 = time.time()
    passes = [("sparse", [BAL_V2, BAL_V3] + list(DODO.get(key, ())), [T_BAL2, T_BAL3, T_DVM, T_DSP, T_DPP], 400_000, t0 + (dl - t0) * 0.55)]
    if key in V4:
        passes.append(("uniswap_v4", [V4[key][0]], [T_V4], 150_000, dl))
    passes = [(n, a, t, c, dl) for n, a, t, c, _ in passes]

    def one(ps):
        name, addrs, topics, cap, pdl = ps
        try:
            lt = Evm(urls, timeout=15).block_number()
        except Exception:  # noqa: BLE001
            lt = 0
        first, src = deploy_block(urls, addrs, lt) if lt else (0, None)
        mid = first + (lt - first) // 3
        allu = list(dict.fromkeys(list(urls) + [u for u in extra if keyless(u)]))
        spans = log_spans(allu, addrs, topics, time.time() + 150, old=mid)
        tg = log_targets(spans)
        i = info[name] = {"deploy_block": first, "deploy_block_source": src, "endpoints_tested": len(spans),
                          "addr_logs_test": [{k: r[k] for k in ("url", "span", "error")} for r in spans if r["span"] or r["url"] in urls]}
        if not tg:                       # 古い区間まで返す接続先が無い → 最新の区間だけでも読む（読めた割合を残す）
            spans = log_spans(urls, addrs, topics, time.time() + 90)
            tg = log_targets(spans)
            i["old_blocks"] = "古い区間を返す接続先が無い。最新の区間だけ読む"
        if not tg:
            i["state"] = "番地つきの eth_getLogs が通る接続先が無い"
            return []
        bu, bs = [u for u, _ in tg], tg[0][1]
        latest = min(r["latest"] for r in spans if r["latest"] and r["span"])
        logs, read, gaps, calls = read_logs(None, None, addrs, topics, latest, pdl, max_logs=cap, threads=10, lo_stop=first, targets=tg)
        i.update(urls=bu, span=bs, spans=[sp for _, sp in tg], latest=latest, logs=len(logs), covered_frac=round(read / (latest + 1 - first), 6), unread_ranges=gaps, calls=calls,
                 capped=len(logs) >= cap, covered_note="covered_frac＝契約が置かれたブロックから最新までのうち、読めた割合")
        return logs
    with ThreadPoolExecutor(2) as ex:
        for lg in ex.map(one, passes):
            out += lg
    info["note"] = "最新から古いほうへ読んだ。covered_frac が 1 未満なら、古い区間の池は読めていない（未調査）"
    return out


def from_logs(key, rd, logs, dl, infos):
    out = []
    v4, b2, b3, dd = {}, {}, set(), {}
    for lg in logs:
        t0, tp, d, em = lg["topics"][0], lg["topics"], lg["data"], lg["address"].lower()
        if t0 == T_V4 and len(tp) == 4 and key in V4 and em == V4[key][0].lower():
            v4[tp[1]] = ("0x" + tp[2][-40:], "0x" + tp[3][-40:], word(d, 0), word(d, 1), addr_word(d, 2))
        elif t0 == T_BAL2 and len(tp) == 3 and em == BAL_V2.lower():
            b2[tp[1]] = "0x" + tp[2][-40:]
        elif t0 == T_BAL3 and len(tp) == 2 and em == BAL_V3.lower():
            b3.add("0x" + tp[1][-40:])
        elif t0 in (T_DVM, T_DSP, T_DPP) and em in [x.lower() for x in DODO.get(key, ())] and word(d, 3):
            dd[addr_word(d, 3)] = (addr_word(d, 0), addr_word(d, 1), em)
    # v4：StateView で流動性と価格
    i4 = infos["uniswap_v4"]
    i4["enumerated"] = len(v4)
    if v4 and key in V4:
        ids = list(v4)
        sv = V4[key][2]
        r = rd.calls([(sv, sel(s) + i[2:]) for i in ids for s in ("getLiquidity(bytes32)", "getSlot0(bytes32)")], batch=400)
        for k, i in enumerate(ids):
            c0, c1, fee, ts, hooks = v4[i]
            L, sq = w(r[2 * k]), w(r[2 * k + 1])
            if L is None or sq is None:
                continue
            ts = ts - (1 << 256) if ts >> 255 else ts
            b0 = int(L / (sq / 2 ** 96)) if sq else 0
            b1 = int(L * (sq / 2 ** 96)) if sq else 0
            out.append(xp("uniswap_v4", i, [c0, c1], [b0 if L else 0, b1 if L else 0], key4=(c0, c1, fee, ts, hooks), hooks=hooks))
        i4["pools_read"] = sum(1 for x in out if x["type"] == "uniswap_v4")
    # Balancer v2
    i2 = infos["balancer_v2"]
    i2["enumerated"] = len(b2)
    ids = list(b2)
    r = rd.calls([(BAL_V2, sel("getPoolTokens(bytes32)") + i[2:]) for i in ids], batch=200)
    n = 0
    for i, x in zip(ids, r):
        if x[0] is not True:
            continue
        try:
            toks, bals, _ = decode(["address[]", "uint256[]", "uint256"], bytes.fromhex(x[1][2:]))
        except Exception:  # noqa: BLE001
            continue
        keep = [(t.lower(), b) for t, b in zip(toks, bals) if t.lower() != b2[i]]       # 池自身の持分トークン（BPT）は組にしない
        if len(keep) >= 2:
            out.append(xp("balancer_v2", i, [t for t, _ in keep], [b for _, b in keep], addr=b2[i]))
            n += 1
    i2["pools_read"] = n
    # Balancer v3
    i3 = infos["balancer_v3"]
    i3["enumerated"] = len(b3)
    ps = list(b3)
    r = rd.calls([(BAL_V3, fn("getPoolTokenInfo(address)", ["address"], [p])) for p in ps], batch=100)
    n = 0
    for p, x in zip(ps, r):
        if x[0] is not True:
            continue
        try:
            toks, _, bals, _ = decode(["address[]", "(uint8,address,bool)[]", "uint256[]", "uint256[]"], bytes.fromhex(x[1][2:]))
        except Exception:  # noqa: BLE001
            continue
        if len(toks) >= 2:
            out.append(xp("balancer_v3", p, [t.lower() for t in toks], list(bals)))
            n += 1
    i3["pools_read"] = n
    infos["dodo_v2"]["from_logs"] = len(dd)
    return out, dd


def sim_v4(key):
    q = V4[key][1]

    def f(x, i, j, amt):
        c0, c1, fee, ts, hooks = x["key4"]
        data = fn("quoteExactInputSingle(((address,address,uint24,int24,address),bool,uint128,bytes))",
                  ["((address,address,uint24,int24,address),bool,uint128,bytes)"], [((c0, c1, fee, ts, hooks), i == 0, min(amt, 2 ** 127), b"")])
        return [(q, data)], lambda rs: bool(w(rs[0]))
    return f


def sim_bal2(x, i, j, amt):
    data = fn("queryBatchSwap(uint8,(bytes32,uint256,uint256,uint256,bytes)[],address[],(address,bool,address,bool))",
              ["uint8", "(bytes32,uint256,uint256,uint256,bytes)[]", "address[]", "(address,bool,address,bool)"],
              [0, [(bytes.fromhex(x["pool"][2:]), 0, 1, amt, b"")], [x["raw"][i], x["raw"][j]], (ZERO, False, ZERO, False)])

    def ok(rs):
        if rs[0][0] is not True:
            return False
        try:
            d = decode(["int256[]"], bytes.fromhex(rs[0][1][2:]))[0]
            return len(d) == 2 and d[1] < 0
        except Exception:  # noqa: BLE001
            return False
    return [(BAL_V2, data)], ok


def sim_bal3(key):
    router = BAL_V3_ROUTER.get(key)

    def f(x, i, j, amt):
        return [(router, fn("querySwapSingleTokenExactIn(address,address,address,uint256,address,bytes)",
                            ["address", "address", "address", "uint256", "address", "bytes"], [x["pool"], x["raw"][i], x["raw"][j], amt, ZERO, b""]))], \
            lambda rs: bool(w(rs[0]))
    return f if router else None


def sim_dodo(x, i, j, amt):
    s = "querySellBase(address,uint256)" if i == 0 else "querySellQuote(address,uint256)"
    return [(x["pool"], fn(s, ["address", "uint256"], [RANDOM, amt]))], lambda rs: bool(w(rs[0]))


def enum_dodo(key, rd, dl, info, dd, pairkeys):
    """DODO v2：工場の getDODOPool(base, quote) を、ほかの池で見つかった組に当てる（ログ不要）。ログで読めた池（NewDVM など）も足す。"""
    facs = DODO.get(key)
    if not facs:
        info["skipped"] = "公式の設定にこのチェーンが無い"
        return []
    pk = list(pairkeys)[:30000]
    info["pairs_asked"], info["pairs_not_asked"] = len(pk), len(pairkeys) - len(pk)
    calls = [(f, fn("getDODOPool(address,address)", ["address", "address"], [a, b])) for (x, y) in pk for (a, b) in ((x, y), (y, x)) for f in facs]
    r = rd.calls(calls, batch=400)
    found = dict.fromkeys(dd)
    for x in r:
        if x[0] is True and len(x[1]) > 130:
            try:
                for a in decode(["address[]"], bytes.fromhex(x[1][2:]))[0]:
                    found[a.lower()] = None
            except Exception:  # noqa: BLE001
                pass
    ps = list(found)
    info["enumerated"] = len(ps)
    det = rd.calls([(p, sel(s)) for p in ps for s in ("_BASE_TOKEN_()", "_QUOTE_TOKEN_()", "getVaultReserve()")], batch=400)
    out = []
    for k, p in enumerate(ps):
        b, q, rs = a_(det[3 * k]), a_(det[3 * k + 1]), det[3 * k + 2]
        if b and q:
            out.append(xp("dodo_v2", p, [b, q], [w(rs, 0) or 0, w(rs, 1) or 0]))
    info["pools_read"] = len(out)
    return out


def p2_chain(c, cn, en_r, fs_r, roots, sec):
    key, t0 = c["key"], time.time()
    dl = t0 + sec
    urls = [h["url"] for h in cn.get("http_ok", [])]
    rd = Reader(urls, key)
    rd.deadline = dl + 20
    res = {"key": key, "name": c["name"], "checked_at": now(), "types": {}, "evidence": []}
    if rd.detect() != "mc3":
        res["state"], res["reason"] = "error", "Multicall3 が使えない"
        return res
    res["state"] = "scanned"
    infos = {t: {"source": SRC[s]} for t, s in (("uniswap_v4", "uniswap_v4"), ("curve", "curve"), ("balancer_v2", "balancer"), ("balancer_v3", "balancer"),
                                                ("solidly_stable", "solidly_other"), ("lb", "lb"), ("maverick_v2", "maverick_v2"), ("dodo_v2", "dodo_v2"))}
    infos["uniswap_v4"]["addresses"] = dict(zip(("PoolManager", "Quoter", "StateView"), V4.get(key, ())))
    infos["curve"]["addresses"] = {"AddressProvider": CURVE_AP}
    infos["balancer_v2"]["addresses"] = {"Vault": BAL_V2}
    infos["balancer_v3"]["addresses"] = {"Vault": BAL_V3, "Router": BAL_V3_ROUTER.get(key)}
    infos["lb"]["addresses"] = {"LBFactory": LB_FACTORIES}
    infos["maverick_v2"]["addresses"] = dict(zip(("Factory", "Quoter"), MAV))
    infos["dodo_v2"]["addresses"] = dict(zip(("DVMFactory", "DSPFactory", "DPPFactory"), DODO.get(key, ())))
    en_pairs = [pr for r in (en_r, fs_r) for pr in ((r or {}).get("arb") or {}).get("pairs", []) if pr.get("status") == "can"]
    xs, logs_info, box = [], {}, {}

    def run_logs():
        try:
            box["logs"] = enum_logs(key, rd, urls, t0 + sec * 0.45, logs_info, extra=[u for u in (c.get("rpc") or []) if isinstance(u, str) and u.startswith("https://")])
        except Exception as e:  # noqa: BLE001
            logs_info["error"] = str(e)[:160]
            box["logs"] = []
    th = threading.Thread(target=run_logs)
    th.start()
    for name, f in (("curve", lambda i: enum_curve(key, rd, dl, i)), ("lb", lambda i: enum_lb(key, rd, dl, i)), ("maverick_v2", lambda i: enum_mav(key, rd, dl, i)),
                    ("solidly_stable", lambda i: enum_solidly(key, rd, t0 + sec * 0.4, i, roots, en_pairs))):
        try:
            xs += f(infos[name])
        except Exception as e:  # noqa: BLE001
            infos[name]["error"] = f"{type(e).__name__}: {str(e)[:120]}"
        print(f"    p2 {key} {name}: {infos[name].get('pools_read')} / {infos[name].get('enumerated')} {infos[name].get('error') or ''}", flush=True)
    th.join()
    res["logs"] = logs_info
    try:
        lx, dd = from_logs(key, rd, box.get("logs") or [], dl, infos)
        xs += lx
    except Exception as e:  # noqa: BLE001
        dd = {}
        res["logs"]["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    for t in ("uniswap_v4", "balancer_v2", "balancer_v3", "dodo_v2"):
        li = logs_info.get("uniswap_v4" if t == "uniswap_v4" else "sparse") or {}
        infos[t]["history_covered_frac"], infos[t]["history_capped"] = li.get("covered_frac"), li.get("capped")
        if t != "dodo_v2":
            print(f"    p2 {key} {t}: {infos[t].get('pools_read')} / {infos[t].get('enumerated')}（ログのさかのぼり {li.get('covered_frac')}）", flush=True)
    # 組の表：新しい型の池と、すでに can の v2/v3 の池
    base = {}
    for pr in en_pairs:
        k = tuple(sorted(lower(t) for t in pr["tokens"]))
        for q in pr["pools"]:
            base.setdefault(k, {})[q["pool"]] = {"pool": q["pool"], "kind": q["kind"], "factory": q.get("factory"), "ok": True, "method": "enum_scan / factory_scan で can"}

    def legs_of(xl):
        d = {}
        for x in xl:
            nt = [norm(key, t) for t in x["raw"]]
            for i in range(len(nt)):
                for j in range(i + 1, len(nt)):
                    if nt[i] != nt[j]:
                        d.setdefault(tuple(sorted((nt[i], nt[j]))), []).append((x, i, j))
        return d
    legs = legs_of(xs)
    try:
        dx = enum_dodo(key, rd, dl, infos["dodo_v2"], dd, set(legs) | set(base))
    except Exception as e:  # noqa: BLE001
        dx = []
        infos["dodo_v2"]["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    xs += dx
    for k, v in legs_of(dx).items():
        legs.setdefault(k, []).extend(v)
    print(f"    p2 {key} dodo_v2: {infos['dodo_v2'].get('pools_read')} / {infos['dodo_v2'].get('enumerated')} {infos['dodo_v2'].get('error') or ''}", flush=True)
    for t, i in infos.items():
        mine = [x for x in xs if x["type"] == t]
        i["token_pairs"] = len({k for k, v in legs.items() if any(x["type"] == t for x, _, _ in v)})
        i["pools_read"] = len(mine)
        i["pools_with_balance"] = sum(1 for x in mine if sum(1 for b in x["bals"] if b) >= 2)
    # 新しい型の池が 1 つだけの組：よく使われる v2/v3 の工場に getPair / getPool を当てて、相手の池を探す
    fcount = {}
    for d in base.values():
        for q in d.values():
            if q.get("factory") and q["kind"] in ("v2", "v3"):
                fcount[(q["factory"], q["kind"])] = fcount.get((q["factory"], q["kind"]), 0) + 1
    top = sorted(fcount, key=lambda k: -fcount[k])
    f2, f3 = [f for f, k in top if k == "v2"][:5], [f for f, k in top if k == "v3"][:3]
    live = lambda x, i, j: bool(x["bals"][i]) and bool(x["bals"][j])   # noqa: E731
    lone = [k for k, v in legs.items() if k not in base and sum(1 for (x, i, j) in v if live(x, i, j)) == 1]
    tf = {}
    for k in legs:
        for t in k:
            tf[t] = tf.get(t, 0) + 1
    lone.sort(key=lambda k: -(tf[k[0]] + tf[k[1]]))
    found, asked = {}, 0
    while asked < len(lone) and time.time() < t0 + sec * 0.68 and (f2 or f3):
        look = lone[asked:asked + 2000]
        calls, tag = [], []
        for (a, b) in look:
            for f in f2:
                calls.append((f, fn("getPair(address,address)", ["address", "address"], [a, b])))
                tag.append(((a, b), f, "v2"))
            for f in f3:
                for fee in FEES:
                    calls.append((f, fn("getPool(address,address,uint24)", ["address", "address", "uint24"], [a, b, fee])))
                    tag.append(((a, b), f, "v3"))
        for (k, f, kind), x in zip(tag, rd.calls(calls, batch=400, threads=8)):
            pa = a_(x)
            if pa:
                found.setdefault(k, []).append({"pool": pa, "kind": kind, "factory": f, "t0": k[0], "t1": k[1]})
        asked += len(look)
    res["lookup"] = {"v2_factories": f2, "v3_factories": f3, "pairs_with_one_new_pool": len(lone), "asked": asked, "not_asked": len(lone) - asked,
                     "pairs_with_v2v3_pool": len(found)}
    # 候補＝新しい型の池（残高あり）が 1 つ以上あり、同じ組の池が合わせて 2 つ以上
    cands = []
    for k, v in legs.items():
        lv = [(x, i, j) for (x, i, j) in v if live(x, i, j)]
        n_other = len(base.get(k, {})) + len(found.get(k, []))
        if lv and len(lv) + n_other >= 2:
            cands.append((k, lv))
    simf = {"curve": sim_curve, "lb": sim_lb, "maverick_v2": sim_mav, "solidly_stable": sim_solidly, "balancer_v2": sim_bal2, "dodo_v2": sim_dodo,
            "uniswap_v4": sim_v4(key) if key in V4 else None, "balancer_v3": sim_bal3(key)}
    # 試算をまとめて投げる（1 つの足＝池・入れるトークン・出すトークン）
    def spread(lv, n=12):                # 1 つの組で試算する池は 12 個まで。型がかたよらないよう、型ごとに順番に取る
        by = {}
        for it in lv:
            by.setdefault(it[0]["type"], []).append(it)
        out = []
        while len(out) < n and any(by.values()):
            for t in list(by):
                if by[t] and len(out) < n:
                    out.append(by[t].pop(0))
        return out
    cands = [(k, spread(lv)) for k, lv in cands]
    jobs, seen, errs = [], {}, {}
    for k, lv in cands:
        for (x, i, j) in lv:
            for (a, b) in ((i, j), (j, i)):
                jk = (x["type"], x["pool"], a, b)
                if jk in seen or not simf.get(x["type"]):
                    continue
                cl, dec = simf[x["type"]](x, a, b, max(1, x["bals"][a] // 10000))
                seen[jk] = None
                jobs.append((jk, cl, dec))
    flat = [c_ for _, cl, _ in jobs for c_ in cl]
    budget = dl - time.time() - sec * 0.12
    CHK = 4000
    rs, pos = [], 0
    while pos < len(flat) and time.time() < t0 + sec * 0.88:
        rs += rd.calls(flat[pos:pos + CHK], batch=40, threads=8)
        pos += CHK
    k0 = 0
    for jk, cl, dec in jobs:
        part = rs[k0:k0 + len(cl)]
        k0 += len(cl)
        if len(part) < len(cl):
            seen[jk] = "unexamined"
        elif all(p[0] is None for p in part):
            seen[jk] = None
        else:
            try:
                seen[jk] = bool(dec(part))
            except Exception:  # noqa: BLE001
                seen[jk] = None
            if seen[jk] is False:
                errs[jk] = why_of(part)
    res["sims"] = {"legs": len(jobs), "calls": len(flat), "calls_done": len(rs), "budget_sec": round(budget)}
    # 相手の v2/v3 の池（getPair / getPool で見つけた分）は、新しい型の池の試算が通った組だけ swap の試算にかける
    callers = [WNATIVE[key]]

    def xstate(x, i, j):
        a, b = seen.get((x["type"], x["pool"], i, j), "unexamined"), seen.get((x["type"], x["pool"], j, i), "unexamined")
        if not simf.get(x["type"]):
            return None, "試算の道具が無い（このチェーンに公式の Router が無い）"
        if "unexamined" in (a, b):
            return "unexamined", None
        if a is True and b is True:
            return True, None
        if a is None or b is None:
            return None, "試算の答えが取れない（接続の失敗）"
        e = errs.get((x["type"], x["pool"], i, j)) or errs.get((x["type"], x["pool"], j, i))
        return False, "見積もりが取り消された：" + e if e else "見積もりが 0 を返した・取り消された"

    def do_pair(item):
        k, lv = item
        pl, okn, und, unex = [], 0, 0, 0
        for (x, i, j) in lv:
            s, why = xstate(x, i, j)
            pl.append({"pool": x["pool"], "kind": x["type"], "ok": s if s != "unexamined" else None, "error": why,
                       **({"native": True} if any(t in (ZERO, EEEE) for t in (x["raw"][i], x["raw"][j])) else {})})
            okn += s is True
            und += s is None
            unex += s == "unexamined"
        xok = okn
        for q in list(base.get(k, {}).values())[:2]:
            pl.append({kk: q.get(kk) for kk in ("pool", "kind", "factory", "ok", "method")})
            okn += 1
        if okn < 2 and okn >= 1 and found.get(k) and time.time() < dl + 60:
            for q in found[k][:4]:
                if okn >= 2:
                    break
                check_any(urls[:2], q, callers)
                pl.append({kk: q.get(kk) for kk in ("pool", "kind", "factory", "ok", "method", "error")})
                okn += q["ok"] is True
                und += q["ok"] is None
        elif okn < 2 and found.get(k) and okn >= 1:
            unex += 1
        if okn >= 2 and xok >= 1:
            st, why = "can", "新しい型の池を含めて、両方向の試算が通った池が 2 つ以上"
        elif unex:
            st, why = "unexamined", "時間切れで試算していない"
        elif und and okn + und >= 2:
            st, why = "undetermined", "試算の答えが取れない池がある"
        else:
            st, why = "cannot", "新しい型の池の試算が両方向に通らない" if not xok else "試算が両方向に通る相手の池が無い"
        return {"id": f"{key}:{k[0]}-{k[1]}", "tokens": list(k), "status": st, "reason": why, "pools": pl}

    with ThreadPoolExecutor(8) as ex:
        pairs = list(ex.map(do_pair, cands))
    arb = {"pools_read": len(xs), "pools_with_balance": sum(i["pools_with_balance"] for i in infos.values()), "token_pairs": len(legs),
           "candidates": len(cands), "examined": 0, "can": 0, "cannot": 0, "undetermined": 0, "unexamined": 0, "by_type_can": {}, "pairs": pairs}
    for p in pairs:
        arb[p["status"]] += 1
        if p["status"] != "unexamined":
            arb["examined"] += 1
        if p["status"] == "can":
            for kd in {q["kind"] for q in p["pools"] if q.get("ok") is True}:
                arb["by_type_can"][kd] = arb["by_type_can"].get(kd, 0) + 1
    for t, i in infos.items():
        i["pairs_can"] = arb["by_type_can"].get(t, 0)
        i["candidates"] = sum(1 for p in pairs if any(q["kind"] == t for q in p["pools"]))
    res["types"], res["arb"] = infos, arb
    res["evidence"] = [ev("official_spec", "；".join(sorted(set(SRC.values())))),
                       ev("onchain_state", "登録簿・工場・金庫の読み取り（Multicall3）と、番地つきの eth_getLogs",
                          {n: {k: (logs_info.get(n) or {}).get(k) for k in ("logs", "covered_frac", "capped")} for n in ("sparse", "uniswap_v4")}),
                       ev("simulation", "v4＝Quoter.quoteExactInputSingle／Curve＝get_dy／Balancer v2＝queryBatchSwap／v3＝Router.querySwapSingleTokenExactIn／"
                          "Solidly＝getAmountOut／LB＝getSwapOut／Maverick＝Quoter.calculateSwap／DODO＝querySellBase・querySellQuote。入れる量は残高の 1 万分の 1")]
    res["rpc_calls"] = rd.evm.calls
    res["seconds"] = round(time.time() - t0)
    return res


def part2(sec):
    chains, conn = load("chains.json", {}), load("conn.json", {})
    en, fs = load_retry("enum_scan.json", {}), load("factory_scan.json", {})
    gd = load("github_dex_roots.json", {}) or {}
    out = {"at": now(), "chains": {}, "sources": SRC}
    jobs = [(chains[k], conn[k], en.get(k), fs.get(k), [x["address"] for x in gd.get(k, {}).get("roots", [])]) for k in P2_CHAINS
            if k in chains and k in conn and (not ONLY or k in ONLY)]
    with ThreadPoolExecutor(len(jobs)) as ex:
        for r in ex.map(lambda j: _safe(p2_chain, *j, sec * 0.9), jobs):
            out["chains"][r["key"]] = r
            a = r.get("arb", {})
            print(f"  p2 {r['key']} {r.get('name')}: {r.get('state')} 池 {a.get('pools_read')} 候補 {a.get('candidates')} can {a.get('can')} cannot {a.get('cannot')} "
                  f"und {a.get('undetermined')} unex {a.get('unexamined')} {r.get('reason') or ''}", flush=True)
    cs = [r for r in out["chains"].values() if r.get("state") == "scanned"]
    tys = sorted({t for r in cs for t in r["types"]})
    out["summary"] = {"chains_attempted": len(out["chains"]), "chains_scanned": len(cs),
                      **{k: sum(r["arb"].get(k, 0) for r in cs) for k in ("pools_read", "pools_with_balance", "candidates", "examined", "can", "cannot", "undetermined", "unexamined")},
                      "by_type": {t: {"chains": sum(1 for r in cs if r["types"][t].get("pools_read")),
                                      "enumerated": sum(r["types"][t].get("enumerated") or 0 for r in cs),
                                      "pools_read": sum(r["types"][t].get("pools_read") or 0 for r in cs),
                                      "pools_with_balance": sum(r["types"][t].get("pools_with_balance") or 0 for r in cs),
                                      "candidates": sum(r["types"][t].get("candidates") or 0 for r in cs),
                                      "pairs_can": sum(r["types"][t].get("pairs_can") or 0 for r in cs)} for t in tys}}
    return out


# =====================================================================
# part3：sim_unsupported の組のやり直し
# =====================================================================
def p3_chain(c, cn, prev, expect, sec, before=None):
    key, dl = c["key"], time.time() + sec
    urls = [h["url"] for h in cn.get("http_ok", [])]
    res = {"key": key, "name": c["name"], "checked_at": now(), "sim_unsupported_before": expect, "before": before, "endpoints": urls,
           "note": "enum_scan は sim_unsupported の組の一覧を残していないので、このチェーンの候補（同じ組に池が 2 つ以上）を全部判定し直した"}
    ranked = [x[0] for x in E.rank_urls_for_logs(urls, E.POOL_T)]
    evm = Evm(ranked + [u for u in urls if u not in ranked], timeout=20)
    latest = None
    for i in range(4):
        try:
            latest = evm.block_number()
            break
        except Exception as e:  # noqa: BLE001
            err = str(e)[:120]
            time.sleep(8)
    if latest is None:
        res["state"], res["reason"] = "no_endpoint", "今は公開の接続先が答えない：" + err
        res["arb"] = {"pools_total": 0, "retried": 0, "examined": 0, "can": 0, "cannot": 0, "undetermined": 0, "unexamined": expect, "pairs": []}
        res["evidence"] = [ev("conn_test", "eth_blockNumber", res["reason"])]
        return res
    res["state"] = "scanned"
    pools = {}
    for _ in range(2):                     # 接続先がたまたま答えなかったときのために、すぐ空で返ったら 1 回だけやり直す
        t1 = time.time()
        logs, res["pool_hist"] = E.scan_hist(ranked or urls, E.POOL_T, latest, min(sec * 0.35, 360))
        pools = pools_from_logs(logs)
        if pools or time.time() - t1 > 60:
            break
        time.sleep(5)
    for pr in (prev or {}).get("pairs", []):             # enum_scan と同じく、スワップのイベントから前に見つけた池も足す
        for q in pr.get("pools", []):
            k = {"v3": "v3", "v2": "v2", "solidly": "solidly"}.get(q.get("kind"))
            if k == "v3" and q.get("dex_type") == "algebra":
                k = "algebra"
            if k and q.get("pool"):
                pools.setdefault(q["pool"].lower(), {"pool": q["pool"].lower(), "kind": k, "factory": q.get("factory"), "t0": pr["tokens"][0], "t1": pr["tokens"][1]})
    # 接続先ごとに、上書きが通るかを 1 回だけ試す（記録用）
    ovr = []
    for u in urls:
        try:
            Evm([u], timeout=15).call("eth_call", [{"to": E.QUOTER, "data": "0x" + "00" * 68}, "latest", {E.QUOTER: {"code": E.QUOTER_CODE}}], tries=1)
            ovr.append({"url": u, "state_override": "取り消されなかった（上書きが無視された）"})
        except Exception as e:  # noqa: BLE001
            s = str(e)
            ovr.append({"url": u, "state_override": "通る" if re.search(r"0x[0-9a-fA-F]{128}", s) else "断る：" + s[:100]})
    res["override_test"] = ovr
    res["arb"] = judge_groups(key, urls, pools, dl + 60)
    a = res["arb"]
    a["pairs_using_plain_sim"] = sum(1 for p in a["pairs"] if any(str(q.get("method") or "").startswith("上書きなし") for q in p["pools"]))
    a["retried"] = a["examined"]
    res["evidence"] = [ev("conn_test", "接続先ごとの eth_call（state override つき）の試し", ovr),
                       ev("onchain_state", "池を作った記録（eth_getLogs）と残高の読み取り"),
                       ev("simulation", "①接続先を変えて上書きつきの swap の試算 ②上書きなし：池の swap を呼び、出金のあとの入金の確認（INSUFFICIENT_INPUT_AMOUNT・K・IIA）で止まることを確かめる")]
    return res


def part3(sec):
    chains, conn = load("chains.json", {}), load("conn.json", {})
    en, pa = load_retry("enum_scan.json", {}), load("arb_scan.json", {}) or {}
    todo = [(k, r["arb"]["sim_unsupported"]) for k, r in en.items() if (r.get("arb") or {}).get("sim_unsupported")]
    bef = {k: {x: en[k]["arb"].get(x) for x in ("pools_total", "candidates", "examined", "can", "cannot", "sim_unsupported", "unexamined")} for k, _ in todo}
    todo = [t for t in todo if not ONLY or t[0] in ONLY]
    out = {"at": now(), "chains": {}}
    print("part3 chains", todo, flush=True)
    with ThreadPoolExecutor(max(1, len(todo))) as ex:
        for r in ex.map(lambda j: _safe(p3_chain, chains[j[0]], conn[j[0]], pa.get(j[0]), j[1], sec * 0.8, bef[j[0]]), todo):
            out["chains"][r["key"]] = r
            a = r.get("arb", {})
            print(f"  p3 {r['key']} {r.get('name')}: 前 {r.get('before')} → 候補 {a.get('candidates')} やり直し {a.get('retried')} can {a.get('can')} cannot {a.get('cannot')} "
                  f"und {a.get('undetermined')} unex {a.get('unexamined')} {r.get('reason') or ''}", flush=True)
    cs = out["chains"].values()
    out["summary"] = {"chains_attempted": len(out["chains"]), "sim_unsupported_before": sum(n for _, n in todo),
                      "before": {x: sum((b.get(x) or 0) for b in bef.values()) for x in ("candidates", "can", "cannot", "sim_unsupported")},
                      "pairs_using_plain_sim": sum(r["arb"].get("pairs_using_plain_sim", 0) for r in cs),
                      **{k: sum(r["arb"].get(k, 0) for r in cs) for k in ("pools_total", "candidates", "examined", "can", "cannot", "undetermined", "unexamined")}}
    return out


# =====================================================================
# v2full：大きい工場（BNB Chain など）の v2 型の池を全部読む（途中から続けられる）
# =====================================================================
def _db(key):
    import sqlite3
    from common import OUT
    db = sqlite3.connect(str(OUT / f"evm_gaps_v2full_{key.split(':')[1]}.sqlite"), check_same_thread=False)
    db.execute("create table if not exists chunks(factory text, lo int, hi int, n_read int, n_funded int, primary key(factory, lo))")
    db.execute("create table if not exists pools(pool blob primary key, factory text, t0 blob, t1 blob)")
    db.execute("create table if not exists sims(pool blob primary key, ok int, err text)")
    db.execute("create table if not exists meta(k text primary key, v text)")
    db.commit()
    return db


def _mc_raw(url, calls, override=None, timeout=40):
    """Multicall3.aggregate3 を 1 回。返り値 ([(ok, hex)], エラー文)。接続・回数制限の失敗は (None, 文)。"""
    data = "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(to, True, bytes.fromhex(d[2:])) for to, d in calls]]).hex()
    params = [{"to": MC3, "data": data}, "latest"] + ([override] if override else [])
    try:
        r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": params}, timeout=timeout,
                          headers={"Content-Type": "application/json", **UA})
        if r.status_code == 429:
            return None, "429"
        j = r.json()
        h = j.get("result") if isinstance(j, dict) else None
        if not isinstance(h, str) or len(h) < 130:
            return None, str(j.get("error") if isinstance(j, dict) else j)[:120]
        res = decode(["(bool,bytes)[]"], bytes.fromhex(h[2:]))[0]
        if len(res) != len(calls):
            return None, "件数が合わない"
        return [(bool(ok), "0x" + b.hex()) for ok, b in res], None
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {str(e)[:80]}"


def v2full_read(key, urls, facs, db, sec, CH=1000):
    """工場ごとに allPairs(i) → getReserves・token0・token1 を読み、両方の残高が 0 でない池を DB に入れる。
    接続先 1 つにつき同時に 1 本だけ。断られたら休んでから続け、区間は列に戻す。"""
    import queue
    dl = time.time() + sec
    done = {(f, lo) for f, lo in db.execute("select factory, lo from chunks")}
    q = queue.Queue()
    for f, n in sorted(facs, key=lambda x: x[1]):
        for lo in range(0, n, CH):
            if (f, lo) not in done:
                q.put((f, lo, min(n, lo + CH)))
    total_chunks = q.qsize()
    lock, st = threading.Lock(), {"chunks": 0, "pairs": 0, "funded": 0, "fail": 0, "retired": []}
    sel_ap, s_r, s_0, s_1 = sel("allPairs(uint256)"), sel("getReserves()"), sel("token0()"), sel("token1()")

    def work(url):
        fails = 0
        while time.time() < dl:
            try:
                f, lo, hi = q.get_nowait()
            except queue.Empty:
                return
            ok = False
            r, err = _mc_raw(url, [(f, sel_ap + pad_int(i)) for i in range(lo, hi)])
            if r is not None and all(x[0] for x in r):
                addrs = ["0x" + x[1][-40:] for x in r]
                det, err = [], None
                for i in range(0, len(addrs), 500):
                    part, err = _mc_raw(url, [(a, s) for a in addrs[i:i + 500] for s in (s_r, s_0, s_1)])
                    if part is None:
                        break
                    det += part
                if err is None:
                    rows = []
                    for j, a in enumerate(addrs):
                        rs, x, y = det[3 * j], det[3 * j + 1], det[3 * j + 2]
                        if w(rs, 0) and w(rs, 1) and a_(x) and a_(y):
                            rows.append((bytes.fromhex(a[2:]), f, bytes.fromhex(a_(x)[2:]), bytes.fromhex(a_(y)[2:])))
                    with lock:
                        db.executemany("insert or replace into pools values(?,?,?,?)", rows)
                        db.execute("insert or replace into chunks values(?,?,?,?,?)", (f, lo, hi, hi - lo, len(rows)))
                        st["chunks"] += 1
                        st["pairs"] += hi - lo
                        st["funded"] += len(rows)
                        if st["chunks"] % 50 == 0:
                            db.commit()
                    ok = True
            if ok:
                fails = 0
                continue
            q.put((f, lo, hi))                 # 読めなかった区間は列に戻す（ほかの接続先が読む）
            fails += 1
            with lock:
                st["fail"] += 1
            if fails >= 8:
                with lock:
                    st["retired"].append((url, str(err)[:60]))
                return
            time.sleep(min(60, 3 * fails * (4 if err == "429" else 1)))

    t0 = time.time()

    def report():
        while time.time() < dl and (q.qsize() or st["chunks"] < total_chunks) and not stop.is_set():
            stop.wait(30)
            print(f"   v2full {key}: {st['chunks']}/{total_chunks} 区間・{st['pairs']} 池・残高あり {st['funded']}・失敗 {st['fail']}・"
                  f"{round(st['pairs'] / max(1, time.time() - t0))} 池/秒・やめた接続先 {len(st['retired'])}", flush=True)
    stop = threading.Event()
    rp = threading.Thread(target=report, daemon=True)
    rp.start()
    with ThreadPoolExecutor(len(urls)) as ex:
        list(ex.map(work, urls))
    stop.set()
    db.commit()
    st["left_chunks"] = q.qsize()
    st["seconds"] = round(time.time() - t0)
    return st


def v2full_judge(key, urls, db, sec, NB=60):
    """同じ組に残高のある池が 2 つ以上ある組を、enum_scan.quote_v2 と同じ swap の試算で判定する（両方向）。
    Multicall3 にまとめて投げる：受け取り先（QUOTER）にコードを上書きで置き、池が出金して呼び戻したときの (送り主, amount0) を取り消しの中身で受け取る。
    送り主は Multicall3 になる（quote_v2 では QUOTER）。それ以外は同じ。結果は DB に残すので途中から続けられる。"""
    dl = time.time() + sec
    db.execute("create index if not exists pools_pair on pools(t0, t1)")
    db.commit()
    groups = {}
    for pool, t0, t1 in db.execute("select pool, t0, t1 from pools where (t0, t1) in (select t0, t1 from pools group by t0, t1 having count(*) >= 2)"):
        groups.setdefault((t0, t1), []).append(pool)
    have = {p: (ok, err) for p, ok, err in db.execute("select pool, ok, err from sims")}
    ovr = {E.QUOTER: {"code": E.QUOTER_CODE}}
    s_r, s_sw = sel("getReserves()"), sel("swap(uint256,uint256,address,bytes)")
    mc_int = int(MC3, 16)
    # 上書きが通る接続先だけ使う（1 回試す）
    good = []

    def probe(u):
        r, err = _mc_raw(u, [(E.QUOTER, "0x12345678" + pad_int(7) + pad_int(9))], override=ovr, timeout=20)
        return u if r and r[0][0] is False and len(r[0][1]) == 130 and word(r[0][1], 0) == 7 else None
    with ThreadPoolExecutor(len(urls)) as ex:
        good = [u for u in ex.map(probe, urls) if u]
    lock = threading.Lock()
    st = {"endpoints_with_override": len(good), "groups": len(groups), "pools_in_groups": sum(len(g) for g in groups.values()), "sim_calls": 0, "fail": 0}
    if not good:
        return st, groups, have
    import queue

    def round_todo():
        """まだ 2 つ通っていない組の、まだ試していない池（組ごとに 2 つずつ）。"""
        todo = []
        for g in groups.values():
            okn = sum(1 for p in g if have.get(p, (None,))[0] == 1)
            if okn >= 2:
                continue
            fresh = [p for p in g if p not in have]
            todo += fresh[:max(2, 2 - okn)]
        return todo

    def sim_batch(url, pools):
        """返り値 {pool: (ok, err)}。接続の失敗は None。"""
        r, err = _mc_raw(url, [("0x" + p.hex(), s_r) for p in pools])
        if r is None:
            return None, err
        out, calls, idx = {}, [], []
        for p, x in zip(pools, r):
            r0, r1 = w(x, 0), w(x, 1)
            if r0 is None or r1 is None:
                out[p] = (0, "残高を読めない")
            elif r0 < 10000 or r1 < 10000:
                out[p] = (0, "残高が無い")
            else:
                for z, rr in ((True, r0), (False, r1)):
                    amt = rr // 10000
                    calls.append(("0x" + p.hex(), s_sw + pad_int(amt if z else 0) + pad_int(0 if z else amt) + pad_addr(E.QUOTER) + pad_int(128) + pad_int(1) + "01".ljust(64, "0")))
                    idx.append((p, amt if z else 0))
        if calls:
            r, err = _mc_raw(url, calls, override=ovr)
            if r is None:
                if len(pools) == 1:       # 1 つだけでも全体が失敗する池（ガスを使い切るトークンなど）
                    return {pools[0]: (0, "試算の全体が失敗：" + str(err)[:60])}, None
                return None, err
            bad = {}
            for (p, a0), x in zip(idx, r):
                good_ = x[0] is False and len(x[1]) == 130 and word(x[1], 0) == mc_int and word(x[1], 1) == a0
                if not good_:
                    bad.setdefault(p, why_of([x]) if x[0] is False else "取り消されなかった")
            for p in {p for p, _ in idx}:
                out[p] = (0, str(bad[p] or "呼び戻しの中身が合わない")[:60]) if p in bad else (1, None)
        return out, None

    rounds = 0
    while time.time() < dl:
        todo = round_todo()
        if not todo:
            break
        rounds += 1
        q = queue.Queue()
        for i in range(0, len(todo), NB):
            q.put(todo[i:i + NB])
        nb0 = q.qsize()
        print(f"   v2full {key} 判定 {rounds} 回目：池 {len(todo)}（{nb0} 回分）", flush=True)

        def work(url):
            fails = 0
            while time.time() < dl:
                try:
                    part = q.get_nowait()
                except queue.Empty:
                    return
                out, err = sim_batch(url, part)
                with lock:
                    st["sim_calls"] += 1
                if out is None:
                    with lock:
                        st["fail"] += 1
                    if len(part) > 1:              # 半分に割って戻す（1 つの池が全体を落とすことがある）
                        h = len(part) // 2
                        q.put(part[:h])
                        q.put(part[h:])
                    else:
                        q.put(part)
                    fails += 1
                    if fails >= 10:
                        return
                    time.sleep(min(30, 2 * fails * (4 if err == "429" else 1)))
                    continue
                fails = 0
                with lock:
                    have.update(out)
                    db.executemany("insert or replace into sims values(?,?,?)", [(p, v[0], v[1]) for p, v in out.items()])
        with ThreadPoolExecutor(len(good)) as ex:
            list(ex.map(work, good))
        db.commit()
    st["rounds"] = rounds
    # 照合：まとめた試算の結果を、enum_scan.pool_check（1 件ずつ・送り主 QUOTER）と 60 個の池で比べる
    import random
    smp = random.Random(1).sample(sorted(have), min(60, len(have)))
    ev_ = Evm(good[:6], timeout=20)
    same = diff = 0
    for p in smp:
        q = {"pool": "0x" + p.hex(), "kind": "v2"}
        try:
            E.pool_check(ev_, q, "latest")
        except Exception:  # noqa: BLE001
            continue
        if q.get("ok") is None:
            continue
        same += (q["ok"] is True) == (have[p][0] == 1)
        diff += (q["ok"] is True) != (have[p][0] == 1)
    st["crosscheck_pool_check"] = {"sampled": len(smp), "same": same, "different": diff}
    return st, groups, have


def merge_pairs(old, new):
    """組の一覧を合わせる。前に決まった判定（can・cannot）を、読めなかった結果（undetermined・unexamined）で上書きしない。can はどちらかが can なら can。"""
    rank = {"can": 3, "cannot": 2, "undetermined": 1, "unexamined": 0}
    by = {p["id"]: p for p in old}
    for p in new:
        o = by.get(p["id"])
        if o is None or rank[p["status"]] > rank[o["status"]]:
            by[p["id"]] = p
    return list(by.values())


def count_pairs(arb):
    for k in ("can", "cannot", "undetermined", "unexamined"):
        arb[k] = sum(1 for p in arb["pairs"] if p["status"] == k)
    arb["candidates"] = len(arb["pairs"])
    arb["examined"] = arb["candidates"] - arb["unexamined"]


def p1_summary(out):
    cs = out["chains"].values()
    out["summary"].update({"v2_pairs_total": sum(r.get("v2_pairs_total") or 0 for r in cs), "v2_pairs_read": sum(r.get("v2_pairs_read") or 0 for r in cs),
                           "v2_pairs_unread": sum(r.get("v2_pairs_unread") or 0 for r in cs),
                           **{k: sum(r["arb"].get(k, 0) for r in cs if r.get("arb")) for k in ("pools_total", "candidates", "examined", "can", "cannot", "undetermined", "unexamined")}})


def v2full(key, sec):
    chains, conn = load("chains.json", {}), load("conn.json", {})
    c = chains[key]
    urls = list(dict.fromkeys([h["url"] for h in conn[key].get("http_ok", [])] + [u for u in (c.get("rpc") or []) if isinstance(u, str) and u.startswith("https://") and keyless(u)]))

    def alive(u):                          # Multicall3 で 500 件が通る接続先だけ
        r, _ = _mc_raw(u, [(MC3, sel("getBlockNumber()"))] * 500, timeout=20)
        return u if r and all(x[0] for x in r) else None
    with ThreadPoolExecutor(len(urls)) as ex:
        good = [u for u in ex.map(alive, urls) if u]
    print(f"v2full {key}: 接続先 {len(urls)} のうち Multicall3 が通る {len(good)}", flush=True)
    db = _db(key)
    cur = load(OUTFILE, {}) or {}
    old = ((cur.get("part1") or {}).get("chains") or {}).get(key) or {}
    # 工場：part1 と同じ候補から
    en, fs = load_retry("enum_scan.json", {}), load("factory_scan.json", {})
    roots = []
    for name, qs in (("github_dex_roots.json", None), ("explorer_roots.json", ("UniswapV2Factory", "UniswapV3Factory", "PancakeFactory", "AlgebraFactory", "PairFactory"))):
        roots += [x["address"] for x in ((load(name, {}) or {}).get(key) or {}).get("roots", []) if qs is None or x.get("query") in qs]
    for r in (en.get(key), fs.get(key)):
        roots += [q["factory"] for pr in ((r or {}).get("arb") or {}).get("pairs", []) for q in pr["pools"] if q.get("factory")]
    roots = list(dict.fromkeys(lower(a) for a in roots))
    facs = None
    for u in good[:6]:
        r, _ = _mc_raw(u, [(a, sel("allPairsLength()")) for a in roots])
        if r is not None:
            facs = [(a, w(x)) for a, x in zip(roots, r) if x[1] and len(x[1]) == 66 and w(x)]
            break
    total = sum(n for _, n in facs)
    print(f"v2full {key}: v2 の工場 {len(facs)}・池 {total}", flush=True)
    rs = v2full_read(key, good, facs, db, sec * 0.6)
    n_read = db.execute("select coalesce(sum(n_read), 0) from chunks").fetchone()[0]
    n_fund = db.execute("select count(*) from pools").fetchone()[0]
    print(f"v2full {key}: 読んだ {n_read}/{total}・残高あり {n_fund}・{rs}", flush=True)
    js, groups, have = v2full_judge(key, good, db, sec * 0.4)
    pairs = []
    fac_of = {}
    for (t0, t1), g in groups.items():
        oks = [p for p in g if have.get(p, (None,))[0] == 1]
        tried = [p for p in g if p in have]
        ta, tb = "0x" + t0.hex(), "0x" + t1.hex()
        if len(oks) >= 2:
            st, why, show = "can", "両方向の試算が通った池が 2 つ以上", oks[:2]
        elif len(tried) < len(g):
            st, why, show = "unexamined", "時間切れで試算していない池がある", (oks + [p for p in g if p not in have])[:2]
        else:
            st, show = "cannot", (oks + [p for p in g if have[p][0] != 1])[:3]
            why = "試算が通る池が 2 つ無い：" + str(next((have[p][1] for p in g if have[p][0] != 1), ""))[:60]
        pairs.append({"id": f"{key}:{ta}-{tb}", "tokens": [ta, tb], "status": st, "reason": why, "n_pools": len(g),
                      "pools": [{"pool": "0x" + p.hex(), "kind": "v2", "ok": (have[p][0] == 1) if p in have else None,
                                 "method": "Multicall3 経由の state override の試算（v2full）" if p in have else None,
                                 "error": have[p][1] if p in have else None} for p in show]})
    fmap = {}
    for pr in pairs:
        for q in pr["pools"]:
            fmap[bytes.fromhex(q["pool"][2:])] = q
    for i in range(0, len(fmap), 900):
        ks = list(fmap)[i:i + 900]
        for p, f in db.execute("select pool, factory from pools where pool in (%s)" % ",".join("?" * len(ks)), ks):
            fmap[p]["factory"] = f
    # 書き込み：前の判定を、読めなかった結果で上書きしない
    with LOCK:
        cur = load(OUTFILE, {}) or {}
        ch = cur["part1"]["chains"].setdefault(key, {"key": key, "name": c["name"], "arb": {"pairs": []}})
        arb = ch["arb"]
        before = {k: arb.get(k) for k in ("candidates", "can", "cannot", "undetermined", "unexamined")}
        arb["pairs"] = merge_pairs(arb.get("pairs", []), pairs)
        count_pairs(arb)
        arb["pools_total"] = max(arb.get("pools_total") or 0, n_fund)
        ch["v2_pairs_total"], ch["v2_pairs_read"], ch["v2_pairs_unread"] = total, n_read, total - n_read
        ch["v2full"] = {"at": now(), "before": {**before, "v2_pairs_read": old.get("v2_pairs_read")}, "endpoints_used": len(good), "factories": len(facs),
                        "pairs_total": total, "pairs_read": n_read, "pairs_unread": total - n_read, "pools_funded": n_fund, "read": rs, "judge": js,
                        "checkpoint": f"data/coverage/evm_gaps_v2full_{key.split(':')[1]}.sqlite",
                        "note": "v2 型の池だけ。残高あり＝両方の残高が 0 でない。試算は enum_scan.quote_v2 と同じ swap を Multicall3 にまとめたもの（送り主が Multicall3 になる）"}
        ch.setdefault("evidence", []).append(ev("onchain_state", "工場の allPairs(i) と池の getReserves・token0・token1（Multicall3、公開の接続先）", {"read": n_read, "total": total}))
        ch["evidence"].append(ev("simulation", "池の swap の eth_call（受け取り先のコードを上書き。Multicall3 にまとめて両方向）", js))
        p1_summary(cur["part1"])
        cur["at"] = now()
        cur["summary"]["part1"] = cur["part1"]["summary"]
        save(OUTFILE, cur)
    print("v2full", key, {k: arb[k] for k in ("candidates", "examined", "can", "cannot", "undetermined", "unexamined")}, "前", before, js, flush=True)


def p2fix(sec):
    """part2 の手直し：①時間切れで試算していない組（相手の v2/v3 の池）をやり直す ②Balancer v3 の金庫が止まっているかを読んで残す
    ③solidly_stable の数え方をそろえる（enumerated＝stable の池の数。工場の全部の池は factory_pools_read）。"""
    chains, conn = load("chains.json", {}), load("conn.json", {})
    with LOCK:
        cur = load(OUTFILE, {}) or {}
    p2 = cur["part2"]
    for key, r in p2["chains"].items():
        if r.get("state") != "scanned":
            continue
        urls = [h["url"] for h in conn[key].get("http_ok", [])]
        rd = Reader(urls, key)
        rd.detect()
        t = r["types"]
        b3 = t["balancer_v3"]
        x = rd.calls([(BAL_V3, sel("isVaultPaused()")), (BAL_V3, sel("getVaultPausedState()"))])
        if x[0][0] is True:
            b3["vault_paused"] = bool(w(x[0]))
            b3["vault_pause_window_end"], b3["vault_buffer_period_end"] = w(x[1], 1), w(x[1], 2)
            b3["evidence"] = ev("onchain_state", f"eth_call {BAL_V3} isVaultPaused() / getVaultPausedState()", {"paused": b3["vault_paused"]})
            if b3["vault_paused"]:
                b3["note"] = "金庫（Vault）が止められている。swap の見積もり（Router.querySwapSingleTokenExactIn）は VaultPaused() で取り消される＝今は swap できない"
        ss = t["solidly_stable"]
        if "factory_pools_read" not in ss:
            ss["factory_pools_read"] = sum(v["read"] for v in ss.get("factories", {}).values())
            ss["factory_pools_unread"] = sum(v["unread"] for v in ss.get("factories", {}).values())
            ss["enumerated"] = sum(v["stable"] for v in ss.get("factories", {}).values())
            ss["note"] = "工場の池を全部読み、stable() が true の池だけを数えた（volatile の池は v2 型として enum_scan・factory_scan が数える）"
        lk = r.get("lookup") or {}
        todo = [p for p in r["arb"]["pairs"] if p["status"] == "unexamined"]
        fixed = 0
        for p in todo:
            a, b = p["tokens"]
            calls, tag = [], []
            for f in lk.get("v2_factories", []):
                calls.append((f, fn("getPair(address,address)", ["address", "address"], [a, b])))
                tag.append((f, "v2"))
            for f in lk.get("v3_factories", []):
                for fee in FEES:
                    calls.append((f, fn("getPool(address,address,uint24)", ["address", "address", "uint24"], [a, b, fee])))
                    tag.append((f, "v3"))
            okn = sum(1 for q in p["pools"] if q.get("ok") is True)
            und = 0
            for (f, kind), y in zip(tag, rd.calls(calls)):
                pa = a_(y)
                if not pa or okn >= 2 or any(q["pool"] == pa for q in p["pools"]):
                    continue
                q = {"pool": pa, "kind": kind, "factory": f, "t0": a, "t1": b}
                check_any(urls[:3], q, [WNATIVE[key]])
                p["pools"].append({kk: q.get(kk) for kk in ("pool", "kind", "factory", "ok", "method", "error")})
                okn += q["ok"] is True
                und += q["ok"] is None
            if okn >= 2:
                p["status"], p["reason"] = "can", "新しい型の池を含めて、両方向の試算が通った池が 2 つ以上"
            elif und:
                p["status"], p["reason"] = "undetermined", "試算の答えが取れない池がある"
            else:
                p["status"], p["reason"] = "cannot", "試算が両方向に通る相手の池が無い"
            fixed += 1
        if todo:
            count_pairs(r["arb"])
            r["arb"]["by_type_can"] = {}
            for p in r["arb"]["pairs"]:
                if p["status"] == "can":
                    for kd in {q["kind"] for q in p["pools"] if q.get("ok") is True}:
                        r["arb"]["by_type_can"][kd] = r["arb"]["by_type_can"].get(kd, 0) + 1
            for tn, i in t.items():
                i["pairs_can"] = r["arb"]["by_type_can"].get(tn, 0)
        print(f"  p2fix {key}: 試算し直した組 {fixed}・Balancer v3 の金庫が止まっている＝{b3.get('vault_paused')}", flush=True)
    cs = [r for r in p2["chains"].values() if r.get("state") == "scanned"]
    sm = p2["summary"]
    sm.update({k: sum(r["arb"].get(k, 0) for r in cs) for k in ("candidates", "examined", "can", "cannot", "undetermined", "unexamined")})
    for tn, v in sm["by_type"].items():
        v["enumerated"] = sum(r["types"][tn].get("enumerated") or 0 for r in cs)
        v["pairs_can"] = sum(r["types"][tn].get("pairs_can") or 0 for r in cs)
    sm["by_type"]["solidly_stable"]["factory_pools_read"] = sum(r["types"]["solidly_stable"].get("factory_pools_read") or 0 for r in cs)
    sm["by_type"]["balancer_v3"]["chains_vault_paused"] = sum(1 for r in cs if r["types"]["balancer_v3"].get("vault_paused"))
    with LOCK:
        now_ = load(OUTFILE, {}) or {}
        now_["part2"] = p2
        now_["summary"]["part2"] = sm
        now_["at"] = now()
        save(OUTFILE, now_)
    print("p2fix", {k: v for k, v in sm.items() if k != "by_type"}, flush=True)


def save_part(name, obj):
    with LOCK:
        cur = load(OUTFILE, {}) or {}
        cur[name] = obj
        cur["at"] = now()
        cur["summary"] = {k: cur[k].get("summary") for k in ("part1", "part2", "part3") if k in cur}
        cur["note"] = "読むだけの調査。can＝同じ組に両方向の試算が通った池が 2 つ以上。undetermined＝試算の答えが取れない。unexamined＝時間の上限で読んでいない。"
        save(OUTFILE, cur)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    sec = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
    if len(sys.argv) > 3:
        ONLY.update(sys.argv[3].split(","))
    if what == "v2full":               # python evm_gaps.py v2full <秒> <chain key>
        for k in sorted(ONLY) or ["eip155:56"]:
            v2full(k, sec)
        return
    if what == "p2fix":
        p2fix(sec)
        return
    parts = {"part1": part1, "part2": part2, "part3": part3}
    names = list(parts) if what == "all" else [what]

    def run(n):
        o = parts[n](sec)
        save_part(n, o)
        print(n, o["summary"] if n != "part2" else {k: v for k, v in o["summary"].items() if k != "by_type"}, flush=True)
        if n == "part2":
            for t, v in o["summary"]["by_type"].items():
                print("   ", t, v, flush=True)
    ths = [threading.Thread(target=run, args=(n,)) for n in names]
    for t in ths:
        t.start()
    for t in ths:
        t.join()


if __name__ == "__main__":
    main()
