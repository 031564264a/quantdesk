"""fb_mint_steth_pls：PulseChain に写った Lido で stETH を定価（1 PLS ＝ 1 枚）で発行し、同じ取引で v2 の池に売る。いくらの入札なら何ブロック取れるかを毎ブロック数える paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。実資金なし・送信なし・鍵なし・依頼（intents）なし。清算でない。元手なし（池から先に WPLS を受け取る形）。
まねた相手（notes/earners の 0x31018029。調べたのは scout-pc、12-25 15:52）：
  契約 0x31018029997542ba037af7e4b0dc6e92426650e0（関数の代わりに狙うブロック番号を渡す）。8.6 時間で +4,100,820 PLS（約 20.9 ドル。口座の残高で締めた値、ガスの後）。
  証拠の取引：0x33061c43ee5c4fb473e797bb3d4872eab5143a9c1073350ae134f8f181742da1、0x594406f3ae283224793a8309bf9e1b316c524c2a84278bb02b228705fd16b180。
しくみ：発行の枠は 1 ブロックに 23.4375 枚ずつ戻る（15 万枚 ÷ 6,400 ブロック）。1 枚が池で 約 234 PLS に売れるので、枠 1 つで 約 +5,446 PLS（約 0.028 ドル）。1 日 約 8,640 ブロック。
  本物の状態での eth_call（12-25 16:05、contracts/MintSell.sol を仮の番地に置き、ブロック番号だけ 1 つ進めた）：枠 1 つで +5,446.53 PLS、2 つで +10,893.04 PLS。相手の受領書の 約 5,449 とほぼ同じ。
期待値：1 日 約 21 ドル（**仮定つきの計算。未実現**。基本料の 9〜12 倍で毎ブロック入れ、相手が値を変えないとき。10 倍で 144 ブロックのうち 24 勝ち）。
  12-25 17:38 に丸 1 日（24.7 時間）へならした 144 ブロックで測り直した値（tools/mint_bids_pls.py。6 時間ごとの 4 区間とも +16.9〜+24.8 ドル）。始めの 134 ブロックだけの計算は 約 32 ドルだった。
  20 倍で +12.9、30 倍で −16.1 ドル。144 のうち 42 はブロックの作り手が自分で入れていて取れない。**相手がこちらを見て値を上げれば、残りは 0 に近づく**。
うまくいっている印：model の 10〜15 倍の usd_day がプラスのまま続く。gross_pls が 5,000 前後。
だめな印：model がどの倍率でもマイナス（値が上がった）。gross_pls が下がり続ける（池の WPLS が減った）。errors が毎回。
待っている出来事：無し（毎ブロック）。最後に起きた：12-25 のブロック 28,395,260。一度きり：いいえ（池の WPLS 約 18.5 億 ＝ 約 9,460 ドルが尽きるまで）。
**live/ は付けていない**：1 件の残りが 0.05 ドル未満の市場には付けない決まり（12-23 オーナー決定）。出すかどうかはオーナーの判断。要るもの：PLS のガス代、毎ブロック 1 本を狙って送る仕組み。
弱いところ：取り合いに負けて取り消しになった相手の入札は、発行の印に出ないので見えない（取れる数を多めに数えうる）。勝ちのガスは 285,000 で数える（本物の状態で 280,000 は足りず 285,000 で通った。払い戻しがあるので実際はこれより少ない見込み）。
  ブロックの作り手が自分で入れる回（基本料の 1.0 倍で先頭）は、どの倍率でも負けと数える。
割り込みはしない（未確定の取引は見ない。確定したブロックだけ）。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_mint_steth_pls"
CHAIN = "pls"
RELAY = "http://127.0.0.1:8545/paper/pls"

EARNERS = ("0x31018029997542ba037af7e4b0dc6e92426650e0",)
LIDO = "0xae7ab96520de3a18e5e111b5eaab095312d7fe84"
PAIR = "0x34243b6878cb49530b2b647f38aa26623dab2509"        # v2 型。token0 = WPLS、token1 = stETH（12-25 に読んだ）
WPLS = "0xa1077a294dde1b09bb078844df40758a5d0f9a27"
USD_PAIR = "0xe56043671df55de5cdf8459710433c10324de0ae"    # PulseX の WPLS/DAI（token0 = WPLS、どちらも 18 桁。fb_keeper_powercity_pls と同じ）。ドルへの換算だけ
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # RUNTIME に埋めた owner（鍵は無い。eth_call の from に使うだけ）
DRY_ADDR = "0x00000000000000000000000000000000000fb2f1"    # 仮の置き場所（契約は未デプロイ）

E18 = 10 ** 18
BIDS = (9, 10, 12, 15, 20, 30)                             # 基本料の何倍で入れるか
OUR_BID = 10                                               # race_cum に使う倍率
GAS_WIN, GAS_LOSE = 285_000, 25_000                        # 勝ち＝本物の状態で要るガスの上限。負け＝Lido の残高が増えているのを見てやめる道（anvil の受領書。テストが 25,000 未満を確かめる）
SELF_BID = 1.05                                            # これ以下の値段で取った回は、ブロックの作り手（か、その仲間）が自分で入れたと数える
MAX_BLOCKS = 8                                             # 1 回に読むブロック（30 秒で約 3 つ進む）
RECENT = 2_000                                             # model に使う直近のブロックの数（約 5.6 時間）
DAY_BLOCKS = 8_640
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


S_MINT = sel("mintSell(uint256,uint256,uint256,uint256)")
S_RESERVES = sel("getReserves()")
S_TOKEN0, S_TOKEN1 = sel("token0()"), sel("token1()")
T_SUBMITTED = "0x" + kec(b"Submitted(address,uint256,address)").hex()
E_NOROOM = "0x" + sel("NoRoom(uint256)").hex()


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=12):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def call(to, data, block="latest"):
    return bytes.fromhex(rpc("eth_call", [{"to": to, "data": "0x" + data.hex()}, block])[2:])


def simulate(block):
    """block の先頭で入れたときに残る WPLS（ガスの前）。1 つ前の状態のまま、ブロック番号だけ block にして流す。枠が無ければ 0。"""
    d = S_MINT + encode(["uint256"] * 4, [E18, 1_000 * E18, 1, 0])
    try:
        out = rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + d.hex(), "gas": hex(1_000_000)}, hex(block - 1),
                               {DRY_ADDR: {"code": RUNTIME}}, {"number": hex(block)}])
    except RpcError as e:
        if e.data.startswith(E_NOROOM):
            return 0
        raise
    if len(out) != 66:            # 書き換えを無視する提供元は空を返す
        raise RuntimeError("override が効かない")
    return int(out, 16)


def pls_usd():
    r0, r1, _ = decode(["uint112", "uint112", "uint32"], call(USD_PAIR, S_RESERVES))
    return r1 / r0 if r0 else 0.0


def read_block(b, logs):
    """1 ブロック分：基本料・取引の数・発行した人ごとの（送り主, 宛先, 倍率, 枚数）。"""
    h = rpc("eth_getBlockByNumber", [hex(b), False])
    if not h or int(h["number"], 16) != b:
        raise RuntimeError(f"ブロック {b} が読めない")
    base = int(h["baseFeePerGas"], 16)
    mints = []
    for lg in logs:
        t = rpc("eth_getTransactionByHash", [lg["transactionHash"]])
        if not t:
            raise RuntimeError(f"取引 {lg['transactionHash'][:12]} が読めない")
        mints.append({"tx": lg["transactionHash"], "from": t["from"].lower(), "to": (t.get("to") or "").lower(),
                      "bid": round(int(t["gasPrice"], 16) / base, 2), "n": int(lg["data"][2:66], 16) / 1e18})
    return {"b": b, "base": base, "txs": len(h["transactions"]), "mints": mints}


def outcome(row, bid):
    """この倍率で 1 本入れていたら。win ＝ 先頭に来て枠を取れた、lose ＝ 取り消しでガスだけ払う、none ＝ 空のブロック（入らない・費用 0）。"""
    if not row["txs"]:
        return "none"
    bids = [m["bid"] for m in row["mints"]]
    if any(x <= SELF_BID for x in bids) or max(bids, default=0) >= bid:
        return "lose"
    return "win"


def net_pls(row, bid, gross):
    """gross と返す値は PLS（18 桁を割った数）。"""
    o = outcome(row, bid)
    if o == "none":
        return 0.0
    gas = GAS_WIN if o == "win" else GAS_LOSE
    return (gross if o == "win" else 0.0) - gas * bid * row["base"] / 1e18


def model(rows, usd):
    """倍率ごとの、直近のブロックでの成績。相手は値を変えないという仮定つき。rows の 1 行 = [ブロック, 倍率ごとの (結果, PLS) の並び]。"""
    out = {}
    for i, k in enumerate(BIDS):
        got = [r[1][i] for r in rows]
        net = sum(x[1] for x in got)
        out[str(k)] = {"wins": sum(x[0] == "win" for x in got), "loses": sum(x[0] == "lose" for x in got), "net_pls": round(net),
                       "usd_day": round(net / len(rows) * DAY_BLOCKS * usd, 2) if rows else None}
    return out


def _step(state, res):
    head = int(rpc("eth_blockNumber", []), 16)
    if not state.get("checked"):
        if [("0x" + call(PAIR, s)[-20:].hex()) for s in (S_TOKEN0, S_TOKEN1)] != [WPLS, LIDO]:
            return fail(res, "market_config_bad", "池の通貨の順が違う")
        state["checked"] = True
    rows, last = state.setdefault("rows", []), state.get("fwd", head - 2)
    to = head - 1                                          # 先頭は提供元ごとにずれるので 1 つ手前まで
    if to - last > MAX_BLOCKS:                             # 追いつけない分は読まない（読まなかった数を残す）
        state["skipped"] = state.get("skipped", 0) + to - last - MAX_BLOCKS
        last = to - MAX_BLOCKS
    usd = pls_usd()
    cum, tops = state.setdefault("race_cum", {}), state.setdefault("tops", {})
    if to > last:
        logs = rpc("eth_getLogs", [{"address": LIDO, "topics": [T_SUBMITTED], "fromBlock": hex(last + 1), "toBlock": hex(to)}])
        for b in range(last + 1, to + 1):
            row = read_block(b, [x for x in logs if int(x["blockNumber"], 16) == b])
            gross = simulate(b) / 1e18
            state["fwd"], state["gross"] = b, gross
            if gross <= 0:
                fail(res, "sim_negative")                  # 枠が無い（前のブロックで先まで取られることは無いはず）
                rows.append([b, [["none", 0.0] for _ in BIDS]])      # 12-27：見送りの 0 も 1 日あたりの換算に入れる（前は枠のあるブロックだけの平均を 1 日分に伸ばしていた）
                continue
            got = [[outcome(row, k), round(net_pls(row, k, gross), 1)] for k in BIDS]
            rows.append([b, got])
            o, net = got[BIDS.index(OUR_BID)]
            kind = {"win": "won_race", "lose": "lost_race", "none": "unknown"}[o]
            cum[kind] = cum.get(kind, 0) + 1
            res["observed_blocks"] += 1
            res["observed_model_wins"] += o == "win"
            res["observed_model_net_usd"] = round(res["observed_model_net_usd"] + net * usd, 6)
            for m in row["mints"]:
                tops[m["from"]] = tops.get(m["from"], 0) + 1
            state["last"] = {**row, "base": round(row["base"] / 1e9), "gross_pls": round(gross, 2)}
        del rows[:-RECENT]
        if len(tops) > 60:
            state["tops"] = tops = dict(sorted(tops.items(), key=lambda x: -x[1])[:30])
    else:
        fail(res, "no_opportunity")
    res.update(head=head, pls_usd=usd, gross_pls=round(state.get("gross", 0.0), 2), blocks=len(rows), model=model(rows, usd), race_cum=cum,
               top_minters=sorted(tops.items(), key=lambda x: -x[1])[:6], last_block=state.get("last"), skipped_blocks=state.get("skipped", 0),
               earner_seen=(state.get("last") or {}).get("mints", [{}])[0].get("to") in EARNERS if (state.get("last") or {}).get("mints") else False,
               sim_kind="自分の契約の eth_call ＋ 確定したブロックの入札との突き合わせ（仮定つき。est_net_usd には数えない）")


def step(state: dict) -> dict:
    t = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {},
           "observed_blocks": 0, "observed_model_wins": 0, "observed_model_net_usd": 0.0}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied", f"{type(e).__name__}:{e}")
    res["sec"] = round(time.time() - t, 2)
    return res


# contracts/MintSell.sol を (DRY_OWNER, LIDO, PAIR, WPLS) で置いたときの実行コード（solc 0.8.24、--optimize-runs 200。テストが同じものか確かめる）
RUNTIME = "0x608060405260043610610057575f3560e01c806309b7f4a4146100ab57806310d1e85c146100dd57806323509a2d146100fc5780638da5cb5b14610147578063927ef7fa1461017a578063a8aa1b31146101ad575f80fd5b366100a757336001600160a01b037f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a2716146100a55760405163379aa0fb60e11b815260040160405180910390fd5b005b5f80fd5b3480156100b6575f80fd5b506100ca6100c5366004610923565b6101e0565b6040519081526020015b60405180910390f35b3480156100e8575f80fd5b506100a56100f7366004610952565b610682565b348015610107575f80fd5b5061012f7f000000000000000000000000ae7ab96520de3a18e5e111b5eaab095312d7fe8481565b6040516001600160a01b0390911681526020016100d4565b348015610152575f80fd5b5061012f7f00000000000000000000000000000000000000000000000000000000000fb0e181565b348015610185575f80fd5b5061012f7f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a2781565b3480156101b8575f80fd5b5061012f7f00000000000000000000000034243b6878cb49530b2b647f38aa26623dab250981565b5f811580159061021a5750817f000000000000000000000000ae7ab96520de3a18e5e111b5eaab095312d7fe846001600160a01b03163114155b1561023857604051633d90016760e11b815260040160405180910390fd5b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e11614610281576040516330cd747160e01b815260040160405180910390fd5b5f7f000000000000000000000000ae7ab96520de3a18e5e111b5eaab095312d7fe846001600160a01b031663609c4c6c6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156102de573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061030291906109eb565b90508481111561030f5750835b858110806103245750670de0b6b3a764000081105b8061032d575083155b156103535760405163049c500960e31b8152600481018290526024015b60405180910390fd5b5f807f00000000000000000000000034243b6878cb49530b2b647f38aa26623dab25096001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156103b1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103d59190610a1d565b5090925090505f6103e7600485610a7d565b6103f3906103e5610a96565b90505f8161040c6001600160701b0385166103e8610a96565b6104169190610aad565b6104296001600160701b03861684610a96565b6104339190610ac0565b905084811161045e576040516331708d5960e01b81525f60048201526024810189905260440161034a565b5f805460ff19166001178155604080516020808201899052825180830390910181528183019283905263022c0d9f60e01b9092526001600160a01b037f00000000000000000000000034243b6878cb49530b2b647f38aa26623dab2509169263022c0d9f926104d4928692913091604401610adf565b5f604051808303815f87803b1580156104eb575f80fd5b505af11580156104fd573d5f803e3d5ffd5b50505f805460ff1916905550506040516370a0823160e01b81523060048201527f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a276001600160a01b0316906370a0823190602401602060405180830381865afa15801561056c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061059091906109eb565b9550878610156105bd576040516331708d5960e01b8152600481018790526024810189905260440161034a565b60405163a9059cbb60e01b81526001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e181166004830152602482018890527f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a27169063a9059cbb906044016020604051808303815f875af1158015610649573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061066d9190610b49565b610675575f80fd5b5050505050949350505050565b336001600160a01b037f00000000000000000000000034243b6878cb49530b2b647f38aa26623dab2509161415806106c357506001600160a01b0385163014155b806106d057505f5460ff16155b156106ee5760405163379aa0fb60e11b815260040160405180910390fd5b5f6106fb82840184610b6f565b604051632e1a7d4d60e01b8152600481018290529091507f000000000000000000000000a1077a294dde1b09bb078844df40758a5d0f9a276001600160a01b031690632e1a7d4d906024015f604051808303815f87803b15801561075d575f80fd5b505af115801561076f573d5f803e3d5ffd5b505060405163a1903eab60e01b81525f60048201527f000000000000000000000000ae7ab96520de3a18e5e111b5eaab095312d7fe846001600160a01b0316925063a1903eab9150839060240160206040518083038185885af11580156107d8573d5f803e3d5ffd5b50505050506040513d601f19601f820116820180604052508101906107fd91906109eb565b50604051633d7ad0b760e21b81523060048201527f000000000000000000000000ae7ab96520de3a18e5e111b5eaab095312d7fe846001600160a01b031690638fcb4e5b907f00000000000000000000000034243b6878cb49530b2b647f38aa26623dab250990839063f5eb42dc90602401602060405180830381865afa15801561088a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108ae91906109eb565b6040516001600160e01b031960e085901b1681526001600160a01b03909216600483015260248201526044016020604051808303815f875af11580156108f6573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061091a91906109eb565b50505050505050565b5f805f8060808587031215610936575f80fd5b5050823594602084013594506040840135936060013592509050565b5f805f805f60808688031215610966575f80fd5b85356001600160a01b038116811461097c575f80fd5b94506020860135935060408601359250606086013567ffffffffffffffff808211156109a6575f80fd5b818801915088601f8301126109b9575f80fd5b8135818111156109c7575f80fd5b8960208285010111156109d8575f80fd5b9699959850939650602001949392505050565b5f602082840312156109fb575f80fd5b5051919050565b80516001600160701b0381168114610a18575f80fd5b919050565b5f805f60608486031215610a2f575f80fd5b610a3884610a02565b9250610a4660208501610a02565b9150604084015163ffffffff81168114610a5e575f80fd5b809150509250925092565b634e487b7160e01b5f52601160045260245ffd5b81810381811115610a9057610a90610a69565b92915050565b8082028115828204841417610a9057610a90610a69565b80820180821115610a9057610a90610a69565b5f82610ada57634e487b7160e01b5f52601260045260245ffd5b500490565b8481525f602085602084015260018060a01b03851660408401526080606084015283518060808501525f5b81811015610b265785810183015185820160a001528201610b0a565b505f60a0828601015260a0601f19601f8301168501019250505095945050505050565b5f60208284031215610b59575f80fd5b81518015158114610b68575f80fd5b9392505050565b5f60208284031215610b7f575f80fd5b503591905056fea264697066735822122019c9371be1db08556b2a1b18ebb45680a7799d90049306dabea05cb808fb5eb964736f6c63430008180033"
