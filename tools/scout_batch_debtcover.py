"""稼ぎ手：Aave v3 型の清算の単位が「見ている借金」と、チェーン上の「市場全体の借金」を比べる（12-24 earner-fable-pc）。

なぜ：成績表の debt_total_usd は「単位が知っている借り手の借金の合計」で、市場全体の借金ではない。
借り手の集め方（Borrow のさかのぼり）が届いていないと、知らない借り手の清算は候補に出ないのに、成績表では気づけない
（12-24：fb_liq_morpho_monad は借金の 約 85% の借り手を知らなかった）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。1 単位 4 呼び出し（Multicall3 でまとめる）。
Compound v2 型（COMPTROLLER = のある単位）は Σ totalBorrows × getUnderlyingPrice ÷ 1e36。
市場全体の借金 = Σ 変動の借金トークンの totalSupply × 値段の係の getAssetPrice ÷ BASE_CURRENCY_UNIT。
単位の値は wiki の成績表（先に git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_debtcover.py                 bots/ の POOL = か COMPTROLLER = のある fb_liq_* を全部
  PYTHONUTF8=1 python tools/scout_batch_debtcover.py fb_liq_aave3_avax fb_liq_aave3_linea
出力：単位・チェーン・見ている借金・市場全体の借金・割合（1 行ずつ）。0.8 未満は「借り手が抜けている疑い」。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid

from Crypto.Hash import keccak
from eth_abi import decode, encode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MC = "0xcA11bde05977b3631167028862bE2a173976CA11"


def sel(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return bytes.fromhex(h.hexdigest()[:8])


S_LIST, S_PROV, S_ORACLE, S_UNIT = sel("getReservesList()"), sel("ADDRESSES_PROVIDER()"), sel("getPriceOracle()"), sel("BASE_CURRENCY_UNIT()")
S_DATA, S_PRICE, S_DEC, S_SUPPLY, S_TRY = sel("getReserveData(address)"), sel("getAssetPrice(address)"), sel("decimals()"), sel("totalSupply()"), sel("tryAggregate(bool,(address,bytes)[])")


def quick(chain, calls):
    f = os.path.join(tempfile.gettempdir(), "dc_" + uuid.uuid4().hex + ".json")
    with open(f, "w") as fh:
        json.dump({"calls": [{"method": "eth_call", "params": [{"to": to, "data": "0x" + data.hex()}, "latest"]} for to, data in calls]}, fh)
    o = subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--file", f], capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    os.remove(f)
    try:
        rows = json.loads(o.stdout).get("calls") or []
    except Exception:
        raise RuntimeError((o.stdout + o.stderr)[-200:].strip())
    out = []
    for r in rows:
        v = r.get("result")
        if not isinstance(v, str) or len(v) < 3:
            raise RuntimeError(str(r.get("error") or r)[:200])
        out.append(bytes.fromhex(v[2:]))
    return out


def multi(chain, calls):
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(to, d) for to, d in calls]])
    return decode(["(bool,bytes)[]"], quick(chain, [(MC, data)])[0])[0]


def addr(word):
    return "0x" + word[-20:].hex()


def market_debt(chain, pool, oracle=None):
    """(市場全体の変動の借金 USD, 通貨の数, 値段が読めなかった通貨の数)"""
    word = 10                                           # v3：getReserveData の 11 番目が変動の借金トークン
    try:
        first = quick(chain, [(pool, S_LIST)] + ([] if oracle else [(pool, S_PROV)]))
    except RuntimeError:                                # v2：ADDRESSES_PROVIDER() が無く、借金トークンは 10 番目。値段は ETH 建てのことがある（下の unit）
        first = quick(chain, [(pool, S_LIST), (pool, S_PROV2)])
        word, oracle = 9, None
    assets = list(decode(["address[]"], first[0])[0])
    if not oracle:
        oracle = addr(quick(chain, [(addr(first[1]), S_ORACLE)])[0][:32])
    calls = [(oracle, S_UNIT)]
    for a in assets:
        calls += [(pool, S_DATA + encode(["address"], [a])), (oracle, S_PRICE + encode(["address"], [a])), (a, S_DEC)]
    r = multi(chain, calls)
    unit = int.from_bytes(r[0][1][:32], "big") if r[0][0] and len(r[0][1]) >= 32 else 10 ** 8
    rows = []
    for i, a in enumerate(assets):
        (okd, d), (okp, p), (okc, c) = r[1 + 3 * i: 4 + 3 * i]
        if not okd or len(d) < 32 * (word + 1):
            rows.append(None)
            continue
        rows.append((addr(d[32 * word: 32 * (word + 1)]), int.from_bytes(p[:32], "big") if okp and len(p) >= 32 else 0, int.from_bytes(c[:32], "big") if okc and len(c) >= 32 else 18))
    sup = multi(chain, [(x[0], S_SUPPLY) for x in rows if x])
    total, bad, j = 0.0, 0, 0
    for x in rows:
        if not x:
            bad += 1
            continue
        ok, s = sup[j]
        j += 1
        if not ok or len(s) < 32 or not x[1]:
            bad += 1
            continue
        total += int.from_bytes(s[:32], "big") / 10 ** x[2] * x[1] / unit
    return total, len(assets), bad, (unit if r[0][0] and len(r[0][1]) >= 32 else 0)


S_PROV2 = sel("getAddressesProvider()")
S_MARKETS, S_CORACLE, S_BORROWS, S_UPRICE = sel("getAllMarkets()"), sel("oracle()"), sel("totalBorrows()"), sel("getUnderlyingPrice(address)")


def market_debt_comp(chain, comptroller):
    """Compound v2 型：Σ totalBorrows × getUnderlyingPrice ÷ 1e36（値段は 36 − 桁 で届くので桁は要らない）。"""
    first = quick(chain, [(comptroller, S_MARKETS), (comptroller, S_CORACLE)])
    ms, oracle = list(decode(["address[]"], first[0])[0]), addr(first[1][:32])
    calls = []
    for m in ms:
        calls += [(m, S_BORROWS), (oracle, S_UPRICE + encode(["address"], [m]))]
    r = multi(chain, calls)
    total, bad = 0.0, 0
    for i in range(len(ms)):
        (okb, b), (okp, p) = r[2 * i], r[2 * i + 1]
        if not okb or not okp or len(b) < 32 or len(p) < 32 or not int.from_bytes(p[:32], "big"):
            bad += 0 if (okb and len(b) >= 32 and not int.from_bytes(b[:32], "big")) else 1
            continue
        total += int.from_bytes(b[:32], "big") * int.from_bytes(p[:32], "big") / 1e36
    return total, len(ms), bad


def unit_conf(name):
    src = open(os.path.join(ROOT, "bots", name, "unit.py"), encoding="utf-8").read()
    g = lambda k: (re.search(r'^%s\s*=\s*"([^"]+)"' % k, src, re.M) or [None, None])[1]
    return g("CHAIN"), g("POOL"), g("ORACLE"), g("COMPTROLLER") or g("UNITROLLER")


def board():
    out = {}
    for f in ("runner.scoreboard.json", "runner_ds.scoreboard.json"):
        try:
            s = json.loads(subprocess.check_output(["git", "show", "origin/wiki:status/" + f], cwd=ROOT))
        except Exception:
            continue
        for n, r in (s.get("board") or {}).items():
            v = (r.get("latest") or {}).get("debt_total_usd")
            if isinstance(v, (int, float)):
                out.setdefault(n, v)
    return out


def main(argv):
    names = argv or sorted(n for n in os.listdir(os.path.join(ROOT, "bots")) if n.startswith("fb_liq_") and os.path.exists(os.path.join(ROOT, "bots", n, "unit.py")))
    seen = board()
    for n in names:
        try:
            chain, pool, oracle, comp = unit_conf(n)
        except OSError:
            continue
        if not chain or not (pool or comp) or n not in seen:
            continue
        try:
            total, k, bad, base = market_debt(chain, pool, oracle) if pool else market_debt_comp(chain, comp) + (1,)
        except Exception as e:
            print(json.dumps({"unit": n, "chain": chain, "error": str(e)[:160]}, ensure_ascii=False))
            continue
        ratio = round(seen[n] / total, 3) if total > 0 else None
        print(json.dumps({"unit": n, "chain": chain, "seen_usd": round(seen[n]), "market_usd": round(total), "ratio": ratio,
                          "reserves": k, "unread": bad, "base_unit_read": bool(base), "gap": bool(ratio is not None and ratio < 0.8)}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
