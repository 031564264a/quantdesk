"""偵察役：Reserve の ETH+ を Curve で買い、その場で償還して中身を売る輪を、そのブロックの状態で最後まで流して残りを出す（12-24 scout-pc）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。1 点 5 呼び出し。eth_call の 3 つ目の引数で Multicall3 に WETH を持たせ、
買い（Curve 0x2c683fad）・償還（redeem）・sfrxETH の払い戻し・frxETH → stETH の交換までは本物の関数を流す。
最後の売り（wstETH・weETH は Uniswap v3、frxETH は Curve）だけは見積もりの関数。残りはガスと作り手への払いの前。
注意：帳簿の比（basketsNeeded ÷ 発行枚数 × quote）で償還の量を計算すると、本物より 0.01〜0.05% 多く出て、赤字が黒字に見えた
（26,577,590 は計算 +0.0057 ETH、本物 −0.0035 ETH）。根拠：notes/earners/2026-12-24-ethereum-ethplus-redeem-arb。

使い方（clone の根で）:  PYTHONUTF8=1 python tools/scout_batch_ethplus.py 26609655:100 26577595:46      ブロック:WETH の量
出力：ブロック 量 残り A（frxETH → stETH → wstETH に包んで売る） 残り B（frxETH/WETH のプールで売る）
"""
import os
import sys

from Crypto.Hash import keccak

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_lrtgap import MC, Q, WETH, batch, enc, mc, un, w0  # noqa: E402

RT = "0xE72B141DF173b999AE7c1aDcbF60Cc9833Ce56a8"
POOL = "0x2c683fAd51da2cd17793219CC86439C1875c353e"
WST, WE, SFRX = "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0", "0xCd5fE23C85820F7B72D0926FC9b05b43E359b7ee", "0xac3E018457B222d93114458476f3E3416Abbe38F"
FRX, ST = "0x5E8422345238F34275888049021821E8E08CAa1f", "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
FRX_ST, FRX_WETH = "0x4d9f9D15101EEC665F77210cB999639f760F831E", "0x9c3B46C0Ceb5B9e304FCd6D88Fc50f7DD24B31Bc"
DY, EX = "get_dy(int128,int128,uint256)", "exchange(int128,int128,uint256,uint256)"
QS = "quoteExactInputSingle((address,address,uint256,uint24,uint160))"
NOBODY = "0x000000000000000000000000000000000000dEaD"


def slot(a, s):
    h = keccak.new(digest_bits=256)
    h.update(bytes.fromhex(a[2:].rjust(64, "0")) + s.to_bytes(32, "big"))
    return "0x" + h.hexdigest()


def run(b, dx):
    ov = {WETH: {"stateDiff": {slot(MC, 3): "0x" + hex(dx)[2:].rjust(64, "0")}}}

    def call(cs):
        r = batch("ethereum", [("eth_call", [{"from": NOBODY, "to": MC, "data": mc(cs), "gas": hex(15_000_000)}, hex(b), ov])])[0]
        if not isinstance(r.get("result"), str):
            raise RuntimeError(str(r.get("error"))[:200])
        return un(r["result"])

    def bal(t):
        return (t, enc("balanceOf(address)", [MC]))

    e = w0(call([(POOL, enc(DY, [1, 0, dx]))])[0])
    c = [(WETH, enc("approve(address,uint256)", [POOL, dx])), (POOL, enc(EX, [1, 0, dx, 0])), (RT, enc("redeem(uint256)", [e]))]
    o = call(c + [bal(WST), bal(WE), bal(SFRX)])
    if not all(x[0] for x in o[:3]):
        return None   # 買いか償還が取り消し
    ws, we, sf = (w0(x) for x in o[3:])
    c += [(SFRX, enc("redeem(uint256,address,address)", [sf, MC, MC]))]
    fr = w0(call(c)[3])
    c += [(FRX, enc("approve(address,uint256)", [FRX_ST, fr])), (FRX_ST, enc(EX, [1, 0, fr, 0])), bal(ST)]
    st = w0(call(c)[-1])
    n = len(c)
    ws2 = w0(call(c + [(WST, enc("getWstETHByStETH(uint256)", [st]))])[-1])
    c += [(Q, enc(QS, [WST, WETH, ws + ws2, 100, 0])), (Q, enc(QS, [WST, WETH, ws, 100, 0])), (Q, enc(QS, [WE, WETH, we, 100, 0])),
          (Q, enc(QS, [WE, WETH, we, 500, 0])), (FRX_WETH, enc(DY, [1, 0, fr]))]
    wt, w1, x1, x2, f = (w0(x) for x in call(c)[n:])
    return round((wt + max(x1, x2) - dx) / 1e18, 6), round((w1 + max(x1, x2) + f - dx) / 1e18, 6)


if __name__ == "__main__":
    for z in sys.argv[1:]:
        blk, d = z.split(":")
        try:
            print(blk, d, run(int(blk), int(float(d) * 1e18)), flush=True)
        except (RuntimeError, IndexError) as err:
            print(blk, d, "読めない", str(err)[:150], flush=True)
