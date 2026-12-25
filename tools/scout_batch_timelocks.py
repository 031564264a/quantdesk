"""偵察役：予約されたがまだ実行されていない運営の変更を、番地を絞らず全チェーンで読む（2026-12-25 scout-pc）。

なぜ：清算の基準の引き下げ・償還の口の開き・競売の設定の変更は、実行の 1〜14 日前にタイムロックの印でチェーンに書かれる。
tools/scout_batch_pending.py は番地を知っている所（Euler・Aave）だけを見る。こちらは印だけで探すので、知らないプロトコルも出る。
読む印：CallScheduled（OpenZeppelin のタイムロック）・QueueTransaction（Compound 型）・OperationScheduled（OpenZeppelin の AccessManager）。
使い方（clone の根で。読むだけ・tools/rpc_quick.py を通す）:
  PYTHONUTF8=1 python tools/scout_batch_timelocks.py ethereum,base,… [--days 8] [--runs 3] [--json 出力先]
出力：チェーンごとに、開く時刻がまだ来ていない（または 14 日以内に来た）予約を、宛先・関数ごとに並べる。読めた区間の数も出す。
「実行済みか」は見ていない（呼び出し側で isOperationPending などを聞く）。
"""
import argparse
import collections
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

SIGS = {
    "CallScheduled(bytes32,uint256,address,uint256,bytes,bytes32,uint256)": "oz",
    "QueueTransaction(bytes32,address,uint256,string,bytes,uint256)": "comp",
    "OperationScheduled(bytes32,uint32,uint48,address,address,bytes)": "am",
}
# 名前を付けておく関数（清算の基準・償還・競売・値段の係・手数料に関わるもの）
FUNCS = """setCollateralFactor(address,uint256) setCollateralFactor(address,uint256,uint256) _setCollateralFactor(address,uint256) _setCollateralFactor(address,uint256,uint256)
setLiquidationThreshold(address,uint256) configureReserveAsCollateral(address,uint256,uint256,uint256) setLiquidationIncentive(address,uint256) _setLiquidationIncentive(uint256)
_setPriceOracle(address) setPriceOracle(address) setOracle(address) setAssetSources(address[],address[]) setLTV(address,uint16,uint16,uint32) setLtv(uint256)
updateAssetLiquidateCollateralFactor(address,address,uint64) updateAssetBorrowCollateralFactor(address,address,uint64) updateAssetLiquidationFactor(address,address,uint64)
setEModeCategory(uint8,uint16,uint16,uint16,address,string) addLiquidator(address) setLiquidator(address) setRedemptionFee(uint256) setRedeemFee(uint256) setMintFee(uint256)
upgrade(address,address) upgradeTo(address) upgradeToAndCall(address,bytes) upgradeAndCall(address,address,bytes) deployAndUpgradeTo(address,address) grantRole(bytes32,address) revokeRole(bytes32,address)
updateDelay(uint256) transferOwnership(address) acceptOwnership() setPendingAdmin(address) acceptAdmin() _acceptAdmin() setDelay(uint256) unpause() pause() execute(address,uint256,bytes) executeBatch(address[],uint256[],bytes[])
setFee(uint256) setFees(uint256,uint256) setPrice(uint256) setCap(uint256) setSupplyCap(address,uint256) setBorrowCap(address,uint256) setInterestRateModel(address) _setInterestRateModel(address) _setReserveFactor(uint256)
_reduceReserves(uint256) _supportMarket(address) _setActionsPaused(address[],uint8[],bool) setMarketSupplyCaps(address[],uint256[]) _setMarketSupplyCaps(address[],uint256[]) _setMarketBorrowCaps(address[],uint256[])
setIsBorrowAllowed(uint96,address,bool) unlistMarket(address) mint(address,uint256) burn(uint256) transfer(address,uint256) approve(address,uint256) withdraw(uint256) sweep(address) setKeeper(address) setRewardRate(uint256)
execTransaction(address,uint256,bytes,uint8,uint256,uint256,uint256,address,address,bytes) setMinter(address,bool) setStrategy(address) addStrategy(address,uint256) setWhitelist(address,bool) diamondCut((address,uint8,bytes4[])[],address,bytes)""".split()
PUBLIC_STEP = 5000


def keccak(s):
    from eth_hash.auto import keccak as k
    return "0x" + k(s.encode()).hex()


TOPICS = {keccak(s): k for s, k in SIGS.items()}
NAMES = {keccak(f)[:10]: f for f in FUNCS}


def _word(b, i):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def _bytes_at(b, off):
    n = int.from_bytes(b[off:off + 32], "big")
    return b[off + 32:off + 32 + n]


def decode(lg, ts):
    """印 1 つ → {宛先, 関数番号, 中身, 開く時刻}。ts は印のブロックの時刻（CallScheduled は遅れの秒数しか書かないため）。読めなければ None。"""
    kind = TOPICS.get(lg["topics"][0])
    b = bytes.fromhex(lg["data"][2:])
    if len(b) < 128:
        return None
    try:
        if kind == "oz":        # target, value, data, predecessor, delay（id・番号は印の側）
            data = _bytes_at(b, _word(b, 2))
            return {"kind": kind, "lock": lg["address"], "target": "0x" + b[12:32].hex(), "sel": "0x" + data[:4].hex(), "data": "0x" + data.hex(),
                    "eta": ts + _word(b, 4), "id": lg["topics"][1]}
        if kind == "comp":      # value, signature, data, eta（txHash・target は印の側）
            sig, data = _bytes_at(b, _word(b, 1)).decode("utf-8", "replace"), _bytes_at(b, _word(b, 2))
            return {"kind": kind, "lock": lg["address"], "target": "0x" + lg["topics"][2][26:], "sel": sig or "0x" + data[:4].hex(), "data": "0x" + data.hex(),
                    "eta": _word(b, 3), "id": lg["topics"][1]}
        if kind == "am":        # schedule, caller, target, data
            data = _bytes_at(b, _word(b, 3))
            return {"kind": kind, "lock": lg["address"], "target": "0x" + b[76:96].hex(), "sel": "0x" + data[:4].hex(), "data": "0x" + data.hex(),
                    "eta": _word(b, 0), "id": lg["topics"][1]}
    except (IndexError, ValueError):
        return None
    return None


def quick(chain, calls, tag):
    f = os.path.join(tempfile.gettempdir(), f"scout_timelocks_{chain}_{tag}.json")
    with open(f, "w", encoding="utf-8") as h:
        json.dump({"chain": chain, "calls": calls}, h)
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", f], capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout)["calls"]


def scan(chain, days, runs, per=11):
    head = int(quick(chain, [{"method": "eth_blockNumber", "params": []}], "h")[0]["result"], 16)
    back = min(20000, head - 1)
    two = quick(chain, [{"method": "eth_getBlockByNumber", "params": [hex(x), False]} for x in (head - 5, head - 5 - back)], "t")
    now, old = (int(x["result"]["timestamp"], 16) for x in two)
    bt = max((now - old) / back, 0.02)
    want = int(days * 86400 / bt)
    n = min(runs * per, -(-want // PUBLIC_STEP))
    wins = [(head - 5 - (i + 1) * PUBLIC_STEP + 1, head - 5 - i * PUBLIC_STEP) for i in range(n)]
    ok, rows = 0, []
    for r in range(0, n, per):
        try:
            got = quick(chain, [{"method": "eth_getLogs", "params": [{"topics": [list(TOPICS)], "fromBlock": hex(max(a, 0)), "toBlock": hex(b)}]} for a, b in wins[r:r + per]], f"l{r}")
        except Exception:  # noqa: BLE001  この区切りは読めない。数に入れない
            continue
        for c in got:
            if not isinstance(c.get("result"), list):
                continue
            ok += 1
            for lg in c["result"]:
                bn = int(lg["blockNumber"], 16)
                d = decode(lg, int(now - (head - 5 - bn) * bt))
                if d:
                    rows.append({**d, "chain": chain, "block": bn, "tx": lg["transactionHash"]})
    return {"chain": chain, "head": head, "bt": round(bt, 3), "read_days": round(ok * PUBLIC_STEP * bt / 86400, 2), "ok": ok, "asked": n, "rows": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chains")
    ap.add_argument("--days", type=float, default=8)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    def one(ch):
        try:
            return scan(ch, a.days, a.runs)
        except Exception as e:  # noqa: BLE001
            return {"chain": ch, "err": f"{type(e).__name__}: {str(e)[:60]}", "rows": []}
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(one, a.chains.split(",")))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as h:
            json.dump(res, h)
    now = time.time()
    for r in res:
        if "err" in r:
            print(f"{r['chain']}: 読めない（{r['err']}）")
            continue
        live = [x for x in r["rows"] if x["eta"] > now - 14 * 86400]
        print(f"{r['chain']}: {r['ok']}/{r['asked']} 区間（約 {r['read_days']} 日）、予約 {len(r['rows'])}、これから開く {sum(x['eta'] > now for x in live)}")
        g = collections.Counter((x["lock"], x["target"], NAMES.get(x["sel"], x["sel"]), x["eta"] > now) for x in live)
        for (lock, tgt, sel, fut), n in sorted(g.items(), key=lambda kv: (not kv[0][3], -kv[1]))[:14]:
            print(f"   {'これから' if fut else '開いた後'} {lock[:12]} → {tgt} {sel} ×{n}")


if __name__ == "__main__":
    main()
