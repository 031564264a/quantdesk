"""Base の Compound の割引買い（fb_sweep_comet）を、公式の「条件つきの送信」で前もって待たせる（2027-01-01 オーナー許可「はい」：1 回 最大 5 ドル、この形の負けが 1 日 3 ドルに届いたらその日は止める）。
呼ぶのは live/ai_live.py（qd-ai-exec）だけ。依頼（wait の印）は単位 bots/fb_sweep_comet/unit.py が作る。ほかの単位・チェーンには使わない。

しくみ：署名した取引を、公式の送信の口に base_sendRawTransactionValidity で渡す。条件が全部そろったブロックでだけ入り、期限のブロックを過ぎれば入らない（入らなければ費用は 0）。条件は 3 つ：
  ① 売り場の値段が、割に合う線を越えた ② 割引の在庫が半分より多く残っている ③ いまから LIFE ブロック（5 秒）以内。
値段が動いた取引の後ろに並ぶだけで、待っている他人の取引は見ない（割り込みではない）。
送る前に見るもの（1 本ごと。1 つでも欠けたら出さない）：この部品の今の版の審査・停止スイッチ・AUTO_RELEASE・条件に書く記録が本当に値段と在庫か・売り場を線まで動かした状態での同じ取引の試算（成功・換金できるお金だけが残る・
受け取りがガス代の上限より大きい）・ガス価格の上限・1 回と 1 日の上限・残高。1 度に待つのは 1 本だけ。最悪の額（ガスの枠 × 払う上限 ＋ L1 の費用）を先に帳簿に書き、終わったら実際の額に直す。
1 日の負けは、3 ドルに届いたら止める。最後の 1 本が最悪でも 5 ドルを超えない。口の確かめ（door_test）に今の版が通るまで、本物は 1 本も受けない。
契約の側の守り：run できるのは owner だけ・owner の手取りが下限だけ増えなければ全部取り消し（払うのはガス代だけ）。
止め方：停止スイッチ・AUTO_RELEASE・WAITS を空にする・ai_reviewed.json の _comet_wait を消す。数字と前後の比べは notes/2027-01-01-0300-base-validity-wait.md"""
import hashlib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

try:
    import moon_timed
except ImportError:
    from live import moon_timed

WAITS = {"fb_sweep_comet": "base"}      # この送り方を許した単位 → チェーン。増やすときは人に聞く
TX_USD, DAY_USD = 5.0, 3.0         # 1 本の最悪の額の上限・この形の負け（ガス代 − 受け取り。勝った分とは相殺しない）が 1 日にこの額に届いたら、その日は出さない
DAY_KEY, WON_KEY, N_KEY = "comet_wait_loss_usd", "comet_wait_won_usd", "comet_wait_orders"      # 帳簿の 1 日の行の項目：この形の負け・受け取り・署名した本数
ORDERS_DAY = 5000                  # 1 日に署名する本数の上限（5 秒ごとで約 7 時間分。KMS の費用は 1 万本で 0.15 ドル）
LIFE, BLOCK_SEC = 25, 0.2          # 待つ長さ（ブロック）。Base は 0.2 秒ごと
AHEAD = 4                          # 期限の何ブロック前から、次の 1 本の用意（読み取りと試算）を始めるか
FRESH_SEC, LOOK_SEC, LATE_SEC = 2.0, 0.5, 12.0      # 依頼がこれより古ければ使わない・入ったかを見る間隔・期限の後に受領書を待つ長さ
TOP_BASE, TIP_PART, BUMP = 1.25, 0.8, 1.125      # 払う上限＝基本料金の 1.25 倍 ＋ チップ。チップはいつもの送信の 0.8 倍：同じ番号のいつもの送信が、BUMP 倍以上の値段でいつでも置き換えられる
BUSY_SEC = 5.0                     # いつもの送信が確認の途中で止まっても、この長さで予約を再開する
BUSY = "いつもの送信の途中"
GAS_LEAST = 1.3                    # ガスの枠は、試算で使った量の少なくとも何倍か
NEAR = 0.05                        # 条件に書く記録と、いまの値段・在庫のずれの許し方
COUNT_SEC, STUCK_SEC = 1.5, 1.0    # 番号に数えられていないかを 2 回目に見るまで・いつもの送信が受け付けられてから、この長さたっても番号が使われなければ「置き換えられていない」
DOOR_LIFE = (15, 10, 5)            # 口の確かめ（door_test）の 3 本が待つ長さ（ブロック）
# はっきり断られた（1 本も待っていない）と言える答え。already known・門番の誤り・知らない文は、届いているかもしれないものとして期限まで見る
REFUSED = ("underpriced", "txpool is full", "insufficient funds", "nonce too low", "official door:", "-32601", "-32602", "-32003")
GAS_CAP = 1 << 24                  # 1 本の取引のガスの枠の上限（EIP-7825。Base も、これより大きい枠の取引は受け付けない）
PUSH_GAS = 12_000_000              # 試算の中で、売り場を線まで動かす取引のガスの枠
PRACTICE_SEC = 600                 # 練習の間隔
METHOD = "base_sendRawTransactionValidity"
L1_ROOM, L1_USD = 1.5, 0.001       # L1 の費用：読んだ値の 1.5 倍・少なくともこの額
MASK160 = (1 << 160) - 1
PUSH_ADDR = "0x00000000000000000000000000000000000fc0e8"      # 値段を動かす役の仮の番地（試算の中だけ。中身は bots/fb_sweep_comet/live/Push.sol）
PUSHER = "0x00000000000000000000000000000000000fc0e9"
PUSH_CODE = "0x608060405234801561000f575f80fd5b5060043610610034575f3560e01c8063534fa64e1461020457806379f0964014610229575b5f806100446044600436846103f2565b8101906100519190610419565b90925090505f338184136100855760405180604001604052806008815260200167746f6b656e31282960c01b8152506100a7565b60405180604001604052806008815260200167746f6b656e30282960c01b8152505b60408051600481526024810191829052916100c19161045b565b60408051918290039091206020830180516001600160e01b03166001600160e01b0319909216919091179052516100f8919061045b565b5f60405180830381855afa9150503d805f8114610130576040519150601f19603f3d011682016040523d82523d5f602084013e610135565b606091505b509150505f8180602001905181019061014e919061048d565b6001600160a01b0316335f86136101655784610167565b855b6040516001600160a01b039092166024830152604482015260640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b179052516101b7919061045b565b5f604051808303815f865af19150503d805f81146101f0576040519150601f19603f3d011682016040523d82523d5f602084013e6101f5565b606091505b5050905080610202575f80fd5b005b6102176102123660046104c3565b61023c565b60405190815260200160405180910390f35b610202610237366004610509565b610381565b5f80846001600160a01b03163085600160781b8660405180602001604052805f8152506040516024016102739594939291906105bb565b60408051601f198184030181529181526020820180516001600160e01b0316630251596160e31b179052516102a8919061045b565b5f604051808303815f865af19150503d805f81146102e1576040519150601f19603f3d011682016040523d82523d5f602084013e6102e6565b606091505b50509050806102f3575f80fd5b60408051600481526024810182526020810180516001600160e01b0316633850c7bd60e01b17905290515f916001600160a01b03881691610334919061045b565b5f60405180830381855afa9150503d805f811461036c576040519150601f19603f3d011682016040523d82523d5f602084013e610371565b606091505b5060200151979650505050505050565b61038c86868661023c565b505f836001600160a01b031683836040516103a8929190610617565b5f604051808303815f865af19150503d805f81146103e1576040519150601f19603f3d011682016040523d82523d5f602084013e6103e6565b606091505b50915050805160208201fd5b5f8085851115610400575f80fd5b8386111561040c575f80fd5b5050820193919092039150565b5f806040838503121561042a575f80fd5b50508035926020909101359150565b5f5b8381101561045357818101518382015260200161043b565b50505f910152565b5f825161046c818460208701610439565b9190910192915050565b6001600160a01b038116811461048a575f80fd5b50565b5f6020828403121561049d575f80fd5b81516104a881610476565b9392505050565b803580151581146104be575f80fd5b919050565b5f805f606084860312156104d5575f80fd5b83356104e081610476565b92506104ee602085016104af565b915060408401356104fe81610476565b809150509250925092565b5f805f805f8060a0878903121561051e575f80fd5b863561052981610476565b9550610537602088016104af565b9450604087013561054781610476565b9350606087013561055781610476565b9250608087013567ffffffffffffffff80821115610573575f80fd5b818901915089601f830112610586575f80fd5b813581811115610594575f80fd5b8a60208285010111156105a5575f80fd5b6020830194508093505050509295509295509295565b5f60018060a01b038088168352861515602084015285604084015280851660608401525060a0608083015282518060a08401526105ff8160c0850160208701610439565b601f01601f19169190910160c0019695505050505050565b818382375f910190815291905056"
VERSION = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
_ARM = {"th": None, "new": None, "made": 0.0, "open": {}, "busy": {}, "off": "", "skip": {}, "tried": 0.0, "door": None, "testing": False, "stuck": 0}      # new：いちばん新しい依頼（made はその時刻）、open：チェーン → いま待っている 1 本、
#                                    busy：チェーン → いつもの送信が確認を始めた時刻、off：この起動の間は止める理由、skip：出さなかった理由 → 回数、tried：前に練習した時刻、door：口の確かめの記録、testing：確かめの最中、
#                                    stuck：いつもの送信が、待っている 1 本を置き換えられなかった回数（続けて）
_LOCK, _FILE = threading.Lock(), threading.Lock()
POOL, DRY_POOL = ThreadPoolExecutor(8), ThreadPoolExecutor(8)      # 練習は別の席（本物を待たせない）
NEXT = ThreadPoolExecutor(1)      # 次の 1 本の用意だけの席。用意は断られ続けると何秒も戻らないので、期限の切れた 1 本の精算を待たせない


class Skip(RuntimeError):
    """出さない理由（条件がそろわないだけ。誤りではない）。"""


def word(v):
    return f"{int(v):064x}"


def addr(a):
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", str(a)):
        raise Skip("番地の形が違う")
    return str(a).lower()


def key_of(api, who, slot):
    """対応表（mapping）の、who の値が入っている記録の番号。"""
    return "0x" + api.kec(bytes.fromhex(word(int(who, 16)) + word(slot))).hex()


def conditions(api, w, until):
    """公式の口に渡す条件。3 つ全部がそろった時だけ入る。"""
    return [{"type": "storage", "params": {"address": addr(w["pool"]), "slot": hex(int(w["slot"])), "op": ">=" if w["up"] else "<=", "value": hex(int(w["line"])), "mask": hex(MASK160)}},
            {"type": "storage", "params": {"address": addr(w["asset"]), "slot": key_of(api, addr(w["comet"]), int(w["asset_slot"])), "op": ">=", "value": hex(int(w["least"]))}},
            {"type": "block_number", "params": {"op": "<=", "value": hex(until)}}]


def crossed(w, px):
    return px >= int(w["line"]) if w["up"] else px <= int(w["line"])


def push_call(w):
    """試算の 1 本目：仮の番地から、売り場の値段を線まで動かす。"""
    return {"from": PUSHER, "to": PUSH_ADDR, "gas": hex(PUSH_GAS), "data": "0x534fa64e" + word(int(addr(w["pool"]), 16)) + word(0 if w["up"] else 1) + word(w["line"])}


def simulate(api, ms, chain, to, data, w, moved, fake):
    """1 つのブロックの中で、[いまのまま本番と同じ取引, 売り場を線まで動かす, 本番と同じ取引] を続けて試す（もう越えていれば、最後の 1 つだけ）。→ (最後の取引のログ, 使ったガス)。だめなら例外（出さない）。
    1 つ目は取り消しになるはず：いまのままで黒字なら、待つ条件が関係無いので、いつもの道に任せる。2 つ目は、動かした後の値段（押し役の答え）が本当に線を越えたかまで見る。
    fake：練習の時だけ、在庫があることにする量。"""
    over = {PUSH_ADDR: {"code": PUSH_CODE}, addr(w["pay"]): {"stateDiff": {key_of(api, PUSH_ADDR, int(w["pay_slot"])): "0x" + word(1 << 100)}}} if not moved else {}
    if fake:
        over.setdefault(addr(w["asset"]), {"stateDiff": {}})["stateDiff"][key_of(api, addr(w["comet"]), int(w["asset_slot"]))] = "0x" + word(fake)
    real = {"from": api.OWNER, "to": to, "data": data, "gas": hex(min(int(w["gas"]), GAS_CAP))}
    calls = [real] if moved else [*([] if fake else [real]), push_call(w), real]      # 練習の在庫はいまでも黒字なので、1 つ目は省く
    r = moon_timed.start(api, ms, "r_sim_ms", api.rpc, chain, "eth_simulateV1", [{"blockStateCalls": [{"stateOverrides": over, "calls": calls}], "traceTransfers": True}, "latest"], 4).result()
    c = r[0]["calls"]
    if len(c) != len(calls):
        raise Skip("試算の答えの形が違う")
    errors = str([x.get("error") for x in c])[:160]
    if not moved:
        if not fake and c[0].get("status") != "0x0":
            raise Skip("いまの値段でもう黒字：いつもの道に任せる")
        px = str(c[-2].get("returnData") or "")
        if c[-2].get("status") != "0x1" or not re.fullmatch(r"0x[0-9a-fA-F]{64}", px) or not crossed(w, int(px, 16)):      # 空の答えを 0 と読むと、下向きの線では「越えた」に見える
            raise Skip("試算の中で、売り場を線まで動かせない：" + errors)
    if c[-1].get("status") != "0x1":
        raise Skip("線まで動いた後の試算で取り消し：" + errors)
    return c[-1].get("logs") or [], int(c[-1]["gasUsed"], 16)


def prepare(api, unit, to, it, limits, ms, fake=0):
    """依頼 1 つを確かめて、出す形にする。→ dict。だめなら例外（出さない）。書き込みはしない（練習も同じ関数を通す）。"""
    chain, w, data = it["chain"], it["wait"], it["data"]
    pool, asset, comet = addr(w["pool"]), addr(w["asset"]), addr(w["comet"])
    if {pool, asset, comet, addr(w["pay"])} & {PUSH_ADDR, PUSHER, str(to).lower(), api.OWNER.lower()}:      # 試算の中の役者や、自分の番地を条件に書かせない
        raise Skip("条件の番地が違う")
    if not (0 < int(w["line"]) <= MASK160 and 0 <= int(w["slot"]) < 1 << 256 and int(w["gas"]) > 21_000):
        raise Skip("条件の数字が違う")
    held_at = key_of(api, comet, int(w["asset_slot"]))
    ask = lambda name, method, *params: moon_timed.start(api, ms, name, api.rpc, chain, method, list(params), 3)  # noqa: E731
    f = {"px": ask("r_px_ms", "eth_call", {"to": pool, "data": "0x3850c7bd"}, "latest"), "px_at": ask("r_pxat_ms", "eth_getStorageAt", pool, hex(int(w["slot"])), "latest"),
         "have": ask("r_have_ms", "eth_call", {"to": asset, "data": "0x70a08231" + word(int(comet, 16))}, "latest"), "have_at": ask("r_haveat_ms", "eth_getStorageAt", asset, held_at, "latest"),
         "block": ask("r_base_ms", "eth_getBlockByNumber", "latest", False), "bal": ask("r_bal_ms", "eth_getBalance", api.OWNER, "latest"),
         "l1": ask("r_l1_ms", "eth_call", {"to": moon_timed.GAS_ORACLE, "data": moon_timed.l1_data(data)}, "latest"), "fee": moon_timed.start(api, ms, "r_fee_ms", api.fees, chain, limits)}
    px, have = int(f["px"].result()[2:66], 16), int(f["have"].result(), 16)
    if not px or abs((int(f["px_at"].result(), 16) & MASK160) / px - 1) > NEAR or abs(int(f["have_at"].result(), 16) - have) > have * NEAR:      # 番号が違えば、値はまったく違う。同じ番号でも、別々のブロックの答えなら少しずれる
        raise Skip("条件に書く記録が、いまの値段か在庫と合わない")
    if have + fake < int(w["least"]) or int(w["least"]) <= 0:
        raise Skip("在庫がもう半分より少ない")
    moved = crossed(w, px)
    logs, used = simulate(api, ms, chain, to, data, w, moved, have + fake if fake else 0)
    ok, why, usd = api.cash_delta(chain, to, logs, api.CASH.get(chain) or {})
    if not ok:
        raise Skip(why)
    npx, cap, base = api.native_usd(chain) or 0, api.chain_cap(limits, chain), int(f["block"].result()["baseFeePerGas"], 16)
    if not npx or not cap:
        raise Skip("ガスの上限・価格")
    tip = max(1, int(f["fee"].result()[1] * TIP_PART))
    top = int(base * TOP_BASE) + tip
    if int(top * BUMP) + 1 > int(cap * 1e9):      # いつもの送信が置き換える値段（BUMP 倍）まで、上限に収まる時だけ出す
        raise Skip("ガス価格の上限")
    l1 = max(L1_USD, moon_timed.l1_usd(f["l1"].result(), npx) * L1_ROOM)
    if usd <= used * top / 1e18 * npx + l1:
        raise Skip("受け取りがガス代の上限より小さい")
    wei = min(min(TX_USD - (0.0 if fake else lost(api, chain)), limits.get("x_per_tx_usd", 0)) * 0.999 / npx * 1e18, int(f["bal"].result(), 16) * 0.999) - l1 / npx * 1e18
    gas = min(int(w["gas"]), GAS_CAP, int(wei / top))      # ガスの枠は、1 本の上限・この形の負けの残り・残高に収まる所まで
    if gas < used * GAS_LEAST:
        raise Skip("ガスの枠が、1 本の上限か残高に収まらない")
    return {"unit": unit, "chain": chain, "why": str(it.get("why", ""))[:110], "to": to, "data": data, "at": time.time(), "usd": usd, "used": used, "gas": gas, "top": top, "tip": tip, "npx": npx,
            "worst": gas * top / 1e18 * npx + l1, "moved": moved, "ms": ms, "conds": lambda until: conditions(api, w, until)}


def lost(api, chain):
    """この形の、きょうの負け。いま待っている 1 本の押さえは除く（次の用意は、それが切れてから出すため。入って負けた時は、出す直前の room が止める）。"""
    x = mark(chain)
    return max(0.0, float(api.ledger()[1].get(DAY_KEY, 0.0)) - (x["_"]["hold"] if x else 0.0))


def day_over(api, limits, today, more=0.0):
    """全部の bot を合わせた 1 日の損の上限を超えるか。more：これから足す最悪の額。"""
    return api.others_loss() + today["loss_usd"] - today.get("deploy_usd", 0.0) + more > limits.get("n_daily_loss_usd", 0)


def room(api, limits, worst):
    """上限に収まるか。→ 出さない理由（無ければ None）。"""
    _, today = api.ledger()
    lost = float(today.get(DAY_KEY, 0.0))
    if lost >= DAY_USD:
        return f"この送り方の負けが 1 日の上限に届いた（{lost:.2f} ドル）"
    if today.get(N_KEY, 0) >= ORDERS_DAY:
        return "1 日の本数の上限"
    if worst > min(TX_USD, limits.get("x_per_tx_usd", 0)):
        return "1 本の上限を超える"
    if lost + worst > TX_USD:      # 最後の 1 本が最悪でも、1 日の負けは TX_USD を超えない
        return "この送り方の 1 日の負けが、最後の 1 本で大きくなりすぎる"
    if day_over(api, limits, today, worst):
        return "1 日の損失の上限"
    return None


def stop_now(api, chain):
    """いま出してはいけない理由（無ければ None）。"""
    th = moon_timed._ARM["th"]
    if api.KILL.exists() or not api.SWITCH.exists():
        return "停止スイッチか AUTO_RELEASE"
    if _ARM["off"]:
        return _ARM["off"]
    if api.chain_busy(chain) or checking(chain):
        return BUSY
    if api.burst_quiet(chain) or (th is not None and th.is_alive()):
        return "ほかの送り方が番号を使っている"
    return None


def checking(chain):
    """いつもの送信が、1 件の確認をしている最中か。"""
    return time.time() - _ARM["busy"].get(chain, 0.0) < BUSY_SEC


def mark(chain):
    """いま待っている 1 本（無ければ None）。印には期限がある：何かが途中で落ちて残った印が、ほかの送り方を止め続けないように。"""
    x = _ARM["open"].get(chain)
    return x if x and not x["_"].get("done") and time.time() < x["_"]["dead"] else None


def waiting(chain):
    """このチェーンで、いま待っている 1 本があるか。"""
    return mark(chain) is not None


def taken(api, x):
    """x の番号（か、その後の番号）を、いつもの送信がもう使ったか（別のプログラムの分は、共有の控えで見る）。"""
    return max(api._NONCE.get(x["chain"], (-1, 0.0))[0], api.nonce_shared(x["chain"])) >= x["nonce"]


def refused(api, e):
    """はっきり断られた（1 本も待っていない）と言えるか。言えないものは、届いているかもしれないので、期限まで見る。"""
    text = str(e).lower()
    return "no_answer" not in text and any(k in text for k in REFUSED) if isinstance(e, RuntimeError) else not api.send_unsure(e)


def hold_off(chain, on):
    """いつもの送信（execute）が、1 件の確認を始める時に on、終わったら外す。その間は、新しい 1 本を出さない。
    こちらは open を立ててから busy を見て、向こうは busy を立ててから open を見る。だから、互いに気づかずに同じ番号で 2 本出ることは無い。"""
    if on:
        _ARM["busy"][chain] = time.time()
    else:
        _ARM["busy"].pop(chain, None)


def over(chain, max_fee, tip, cap, fits):
    """いつもの送信が、待っている 1 本と同じ番号を置き換えられる値段。→ (払う上限, チップ, 送らない理由)。cap：ガス価格の上限（wei）、fits(払う上限)：その値段でも黒字で、上限に収まるか"""
    x = mark(chain)
    if not x:
        return max_fee, tip, None
    up, more = max(max_fee, int(x["top"] * BUMP) + 1), max(tip, int(x["tip"] * BUMP) + 1)
    if (up, more) == (max_fee, tip):
        return max_fee, tip, None
    return (up, more, None) if up <= cap and fits(up) else (max_fee, tip, "予約の 1 本を置き換える値段では割に合わない")


def place(api, p, signer, limits):
    """用意した 1 本を出す。→ 記録。出さない・はっきり断られた時は例外（押さえた額は戻す）。"""
    chain, ms, day = p["chain"], p["ms"], datetime.now(timezone.utc).strftime("%Y-%m-%d")
    while checking(chain) and time.time() - p["at"] <= FRESH_SEC:      # いつもの送信の確認（0.2〜0.4 秒）が終わるのを待つ。急落の間は、ほぼ続けて確認が走る
        time.sleep(0.01)
    if time.time() - p["at"] > FRESH_SEC:
        raise Skip("用意してから時間がたった")
    ask = lambda name, method, *a: moon_timed.start(api, ms, name, api.rpc, chain, method, list(a), 3)  # noqa: E731
    f_n, f_id, f_head = ask("r_nonce_ms", "eth_getTransactionCount", api.OWNER, "latest"), ask("r_cid_ms", "eth_chainId"), moon_timed.start(api, ms, "clock_ms", moon_timed.clock, api, chain)
    nonce, cid, head = api.nonce_pick(chain, int(f_n.result(), 16)), int(f_id.result(), 16), f_head.result()[0]      # latest：待っている 1 本を番号に数えない
    until = head + p.get("life", LIFE)
    x = {"at": api.jst(), "unit": p["unit"], "chain": chain, "why": p["why"], "head": head, "until": until, "nonce": nonce, "gas": p["gas"], "tip": p["tip"], "top": p["top"],
         "expected_usd": round(p["usd"], 3), "worst_usd": round(p["worst"], 4), "moved": p["moved"], "ready_ms": round((time.time() - p["at"]) * 1000), 
         "_": {"day": day, "hold": p["worst"], "npx": p["npx"], "to": p["to"], "t": time.time(), "dead": time.time() + (until - head + 10) * BLOCK_SEC + LATE_SEC + 5.0}}
    old, held, _ARM["open"][chain] = mark(chain), False, x      # 先に自分の印を立ててから、相手（いつもの送信・ほかの送り方）を見る。old：待っている 1 本を置き換える時（door_test だけ）の、前の 1 本
    try:
        conds = p["conds"](until)
        why = stop_now(api, chain) or room(api, limits, p["worst"]) or ("ガス価格の上限" if int(p["top"] * BUMP) + 1 > int(api.chain_cap(limits, chain) * 1e9) else None)
        if why:
            raise Skip(why)
        row, held = moon_timed.book(api, day, {"loss_usd": p["worst"], DAY_KEY: p["worst"], N_KEY: 1}), True      # 出す前に、最悪の額を帳簿に書く。書けなければ、ここで止まる（出さない）
        if day_over(api, limits, row):      # 書いた後の値でもう一度：同時に書いた別のプログラムの分も入る
            raise Skip("1 日の損失の上限")
        t1 = time.time()
        raw = api.raw_tx(cid, nonce, signer, p["to"], p["data"], p["gas"], p["top"], p["tip"])
        x["tx"], t2, why = "0x" + api.kec(bytes.fromhex(raw[2:])).hex(), time.time(), stop_now(api, chain)
        if why:
            raise Skip(why)
        try:
            got = api.rpc(chain, METHOD, [raw, {"validity": conds}], timeout=4)
            if str(got).lower() != x["tx"]:
                x["answer"] = str(got)[:80]
        except Exception as e:  # noqa: BLE001
            if refused(api, e):
                raise
            x["unsure"] = str(e)[:80] or type(e).__name__      # 返事が無い・読めないだけ：届いているかもしれないので、期限まで見る
        x.update(sign_ms=round((t2 - t1) * 1000), send_ms=round((time.time() - t2) * 1000))
        return x
    except Exception:
        if old and not old["_"].get("done"):
            _ARM["open"][chain] = old      # 置き換えを断られたら、前の 1 本はまだ待っている
        elif _ARM["open"].get(chain) is x:
            _ARM["open"].pop(chain)
        if held:
            moon_timed.book(api, day, {"loss_usd": -p["worst"], DAY_KEY: -p["worst"]})
        raise


def receipt(api, x):
    try:
        return api.rpc(x["chain"], "eth_getTransactionReceipt", [x["tx"]], timeout=2)
    except Exception:  # noqa: BLE001
        return None


def counted(api, x):
    """ふつうの口が、待っている 1 本を番号に数えているか。入った直後は latest も増え、いつもの送信が同じ番号で置き換えた時は控えに番号があるので、どちらも数えない。"""
    ask = lambda b: int(api.rpc(x["chain"], "eth_getTransactionCount", [api.OWNER, b], timeout=2), 16)  # noqa: E731
    return ask("pending") > x["nonce"] >= ask("latest") and not taken(api, x)


def watch(api, x, then=None):
    """入るか、期限のブロックを過ぎるまで見る。期限の AHEAD ブロック前になったら then()（次の用意）を 1 回呼ぶ。→ (受領書 か None, then の答え)"""
    nxt, seen, t0, looks, hits = None, 0.0, time.time(), [COUNT_SEC / 3, COUNT_SEC], 0
    end = t0 + (x["until"] - x["head"] + 10) * BLOCK_SEC
    while time.time() < end:
        x["_"]["taken"] = x["_"].get("taken") or taken(api, x)      # 共有の控えは約 10 秒で消えるので、見えた時に覚えておく
        if looks and time.time() - t0 >= looks[0]:      # 番号に数えられていないか。数えられると、いつもの送信が 1 つ後の番号を使って詰まる。受領書だけが遅れて見える時と間違えないよう、間をあけて 2 回とも数えていた時だけ止める
            looks = looks[1:]
            try:
                hits += counted(api, x)
            except Exception:  # noqa: BLE001
                pass
            if hits == 2:
                _ARM["off"] = x["counted"] = "口が、待っている 1 本を番号に数えた"
            looks = looks if hits else []
        try:
            head = moon_timed.clock(api, x["chain"])[0]
        except Exception:  # noqa: BLE001  ブロックの知らせが止まっている間は、時計だけで進む
            head = 0
        rec = None
        if head > x["until"] or time.time() - seen >= LOOK_SEC:      # 急落の間はいつもの道が同じ列で読むので、受領書はまばらに聞く
            rec, seen = receipt(api, x), time.time()
        if rec or head > x["until"]:
            return rec, nxt
        if then and head >= x["until"] - AHEAD:
            nxt, then = then(), None
            continue
        time.sleep(BLOCK_SEC / 2)
    return None, nxt


def settle(api, x, rec):
    """押さえた最悪の額を、実際の額に直す。入らなかったと決めるのは、期限のブロックの終わりの状態で、この番号がまだ使われていない時だけ（その後のブロックには入れない）。
    番号が使われていて受領書が無い時は、いつもの送信が同じ番号で置き換えたと分かる時だけ 0 に戻す。どちらとも言えなければ、最悪の額のまま残す（少なく数えない）。"""
    chain, y, began, end, used = x["chain"], x["_"], time.time(), time.time() + LATE_SEC, None      # began：期限のブロックを過ぎた（か、受領書が見えた）時刻。見張りが終わったら、すぐここへ来ること
    while not rec and used is not False and time.time() < end:
        try:
            used = int(api.rpc(chain, "eth_getTransactionCount", [api.OWNER, hex(x["until"])], timeout=2), 16) > x["nonce"]
        except Exception:  # noqa: BLE001  そのブロックをまだ知らない口：聞き直す
            pass
        rec = receipt(api, x) if used is not False else None
        if used and not rec and (y.get("taken") or taken(api, x)) and time.time() > end - LATE_SEC + min(3.0, LATE_SEC / 2):
            used, x["status"], _ARM["stuck"] = False, "replaced", 0
        if not rec and used is not False:
            time.sleep(BLOCK_SEC)
    y["done"] = True
    if _ARM["open"].get(chain) is x:
        _ARM["open"].pop(chain)
    n_at, at = api._NONCE.get(chain, (-1, 0.0))
    if not rec and used is False and "status" not in x and n_at >= x["nonce"] and y["t"] <= at < began - STUCK_SEC:
        # いつもの送信が同じ番号で受け付けられたのに、期限のブロックまで番号が使われなかった：待っている 1 本が道をふさいだとみる。2 回続いたら、この送り方を止める
        _ARM["stuck"] += 1
        x["blocked"] = _ARM["stuck"]
        if _ARM["stuck"] >= 2:
            _ARM["off"] = "いつもの送信が、待っている 1 本を置き換えられない"
    if not rec and used is not False:
        x["status"] = "unknown"      # 押さえた額を、そのまま損として残す
        return x
    paid = won = 0.0
    if rec:
        paid = api.fee_paid_usd(chain, rec, y["npx"])
        if rec["status"] == "0x1" and rec.get("logs"):
            ok, _, usd = api.cash_delta(chain, y["to"], rec["logs"], api.CASH.get(chain) or {})
            won = max(usd or 0.0, 0.0) if ok else 0.0
            x["received_usd"] = round(won, 4) if ok else None
        x.update(status=rec["status"], block=int(rec["blockNumber"], 16), index=int(rec["transactionIndex"], 16), gas_used=int(rec["gasUsed"], 16), gas_usd=round(paid, 6))
        api.nonce_note(chain, x["nonce"])
    x.setdefault("status", "expired")
    n = {"sent": 1, "landed" if rec["status"] == "0x1" else "reverted": 1} if rec else {}
    row = moon_timed.book(api, y["day"], {"loss_usd": paid - y["hold"], DAY_KEY: max(0.0, paid - won) - y["hold"], WON_KEY: won, "profit_usd": won, **n})      # 損の数え方（使ったガス代は全部）は、いつもの送信と同じ
    x["day_loss_usd"] = row[DAY_KEY]
    return x


def close(api, x, rec):
    """精算する。途中で落ちても（帳簿が書けないなど）、待っている印は残さない。その時、押さえた最悪の額は損として残る。"""
    try:
        return settle(api, x, rec)
    except Exception as e:  # noqa: BLE001
        x["_"]["done"] = True
        return {**x, "status": "unknown", "error": f"精算：{str(e)[:120]}"}


# ---------------- 記録 ----------------
def report_path(api):
    return api.OUT.with_name("ai_live_wait.json")


def keep(api, make):
    """記録のファイルの、make(前の中身) が返す項目だけを入れ替える。書けなくても止めない。"""
    try:
        with _FILE:
            old = api.jload(report_path(api), {}) or {}
            api.jsave(report_path(api), {**old, "updated": api.jst(), **make(old)})
    except Exception as e:  # noqa: BLE001
        print("comet_wait keep", str(e)[:120], flush=True)


def note(api, x):
    """1 本の結果を残す。入った・分からないものは rows（最後の 80 本）、入らずに切れたものは idle（最後の 10 本と、合計の数）。"""
    x = {k: v for k, v in x.items() if k != "_"}

    def add(old):
        t = {"orders": 0, "landed": 0, "reverted": 0, "expired": 0, "replaced": 0, "unknown": 0, "gas_usd": 0.0, "received_usd": 0.0, **(old.get("total") or {})}
        k = {"0x1": "landed", "0x0": "reverted"}.get(x["status"], x["status"])
        t.update({"orders": t["orders"] + 1, k: t.get(k, 0) + 1, "gas_usd": round(t["gas_usd"] + x.get("gas_usd", 0.0), 6), "received_usd": round(t["received_usd"] + (x.get("received_usd") or 0.0), 4)})
        name, n = ("idle", 10) if k in ("expired", "replaced") else ("rows", 80)
        row = {**x, "status": None, "result": k} if k == "unknown" else x      # 画面は status を成功・取り消しと読むので、分からないものは空にする
        return {"total": t, name: ((old.get(name) or []) + [row])[-n:], "skip": dict(_ARM["skip"])}
    keep(api, add)
    if x["status"] not in ("expired", "replaced"):
        print("comet_wait", json.dumps(x, ensure_ascii=False)[:900], flush=True)


def skip(api, e):
    """出さなかった理由を数える（起動してから。多い順に 30 個まで）。"""
    k = re.sub(r"[0-9]+(\.[0-9]+)?", "#", str(e))[:90] or type(e).__name__
    _ARM["skip"][k] = _ARM["skip"].get(k, 0) + 1
    if len(_ARM["skip"]) > 30:
        _ARM["skip"] = dict(sorted(_ARM["skip"].items(), key=lambda z: -z[1])[:20])
    if _ARM["skip"].get(k, 0) in (1, 10, 100, 1000):
        keep(api, lambda old: {"skip": dict(_ARM["skip"])})


# ---------------- 1 本ずつ続ける ----------------
def ready(api):
    """いちばん新しい依頼を用意する。だめなら理由を数えて、次の新しい依頼を待つ。FRESH_SEC の間、新しいものが来なければ None。"""
    end = time.time() + FRESH_SEC
    while time.time() < end:
        with _LOCK:
            new, _ARM["new"] = _ARM["new"], None
        if new and time.time() - new[0] <= FRESH_SEC:
            try:
                return prepare(api, new[1], new[2], new[3], api.load_limits(), {})
            except Exception as e:  # noqa: BLE001
                skip(api, e)
                end = time.time() + FRESH_SEC
        time.sleep(0.02)
    return None


def run(api, signer_fn):
    """依頼が続く間：用意 → 出す → 期限まで見る（期限の少し前に次を用意）→ 精算、を 1 本ずつ。"""
    p = None
    while True:
        p = p or ready(api)
        if p is None:
            return
        try:
            x = place(api, p, signer_fn(), api.load_limits())
        except Exception as e:  # noqa: BLE001
            skip(api, e)
            if str(e) == BUSY:      # 確かめている間に、いつもの送信の確認が始まった：用意した 1 本は捨てずに、空くのを待つ（古くなれば place が断る）
                continue
            up = p["worst"] * BUMP
            p = {**p, "bumped": True, "top": int(p["top"] * BUMP) + 1, "tip": int(p["tip"] * BUMP) + 1, "worst": up} if "underpriced" in str(e) and not p.get("bumped") else None      # 前の 1 本がまだ残っている：1 回だけ値段を上げて出し直す
            continue
        rec, nxt = watch(api, x, lambda: NEXT.submit(ready, api))
        note(api, close(api, x, rec))      # 次の用意を待たずに、先に精算する
        p = nxt.result() if nxt else None


def arm(api, unit, to, it, signer_fn, made, reviewed):
    """依頼を受け取る（made：単位が作った時刻）。待っている間に来たものは、次の 1 本に使う。→ 状態の文"""
    chain, w = WAITS.get(unit), it.get("wait")
    if unit not in reviewed or "sha256:" + VERSION not in str(reviewed.get("_comet_wait", "")):      # この部品も、別の役が今の版を審査するまで動かない
        return "予約：まだ審査されていない"
    if not chain or it.get("chain") != chain or not isinstance(w, dict) or w.get("practice") or not to:
        return "予約：許していない単位・チェーン"
    if door(api).get("passed") != VERSION[:16]:
        return "予約：口の確かめがまだ"
    with _LOCK:
        if _ARM["testing"]:
            return "予約：口の確かめの最中"
        if made <= _ARM["made"]:
            return "予約：もう受けた"
        _ARM["new"], _ARM["made"] = (made, unit, to, it), made
        if _ARM["th"] is None or not _ARM["th"].is_alive():
            _ARM["th"] = threading.Thread(target=run, args=(api, signer_fn), daemon=True)
            _ARM["th"].start()
    return "予約：受けた"


# ---------------- 練習：出さずに、署名の直前まで通す・公式の口の確かめ ----------------
class Dry:
    """練習に渡す ai_live。読むだけの名前とメソッドのほかは、呼んだ瞬間に例外になる：署名（raw_tx）・送信・帳簿の書き込みには届かない。"""
    NAMES = frozenset({"OWNER", "CASH", "cash_delta", "native_usd", "chain_cap", "nonce_pick", "timed", "fees", "kec", "jst"})
    METHODS = frozenset({"eth_call", "eth_simulateV1", "eth_getBlockByNumber", "eth_getBalance", "eth_getStorageAt", "eth_getTransactionCount", "eth_chainId", "qd_newHead"})
    pool = property(lambda self: DRY_POOL)

    def __init__(self, api):
        self._api = api

    def __getattr__(self, name):
        if name not in self.NAMES:
            raise RuntimeError(f"練習では使えない：{name}")
        return getattr(self._api, name)

    def rpc(self, chain, method, params, timeout=15):
        if method not in self.METHODS:
            raise RuntimeError(f"練習では使えない：{method}")
        return self._api.rpc(chain, method, params, timeout)


def practice(api, unit, to, src, limits):
    """単位が置いた作り物の予約（在庫があることにしたもの）を、本物と同じ関数で、署名の直前まで通す。→ 記録（ai_live_wait.json の practice、最後の 60 回）"""
    row, ms, t0 = {"at": api.jst(), "ok": False}, {}, time.time()
    try:
        if not isinstance(src, dict) or not src.get("wait") or time.time() - float(src.get("t") or 0) > api.PRACTICE_OLD_SEC:
            raise Skip("単位が置いた練習の予約が無いか、古い")
        dry = Dry(api)
        p = prepare(dry, unit, to, src, limits, ms, int(src["stock"]["add"]))
        row.update(prep_ms=round((time.time() - t0) * 1000), expected_usd=round(p["usd"], 2), worst_usd=round(p["worst"], 4), gas=p["gas"], used=p["used"], moved=p["moved"])
        head, _ = moon_timed.clock(dry, p["chain"])
        row.update(ok=True, conds=len(json.dumps(p["conds"](head + LIFE))), ready_ms=round((time.time() - t0) * 1000))
    except Exception as e:  # noqa: BLE001
        row["why"] = str(e)[:200]
    row["ms"] = dict(ms)
    keep(api, lambda old: {"practice": ((old.get("practice") or []) + [row])[-60:]})
    return row


def door(api):
    """口の確かめの記録。passed：最後に全部通った版。本物の予約は、いまの版が通るまで受けない（arm）。"""
    if _ARM["door"] is None:
        _ARM["door"] = (api.jload(report_path(api), {}) or {}).get("door") or {}
    return _ARM["door"]


def door_test(api, unit, to, signer_fn, limits):
    """公式の口の確かめ（1 日 1 回と、この部品が変わった後。静かな時だけ）。決して成り立たない条件（自分の契約の owner の記録が 1 以下で、2^255 以上。形は本物と同じ 3 つ）を付けた、自分あて・金額 0・ガス 21,000 の取引を 3 本。
    本物と同じ place・watch・settle を通す（帳簿・上限・停止スイッチも同じ）。見るもの：受け付けられるか（1 本目）・待っている 1 本を、同じ番号の少し高い 1 本で置き換えられるか（2 本目。いつもの送信が
    予約に道をふさがれないために要る）・切れた後に、同じ番号で次を出せるか（3 本目）・番号が使われないか・ふつうの口が番号に数えないか。→ 記録（ai_live_wait.json の door）
    入ってしまった・番号に数えられた時は、通った印を消す（本物も止まる）。口の一時の不調だけなら、前に通った印は残す。"""
    chain, rows, open_ = WAITS[unit], [], []
    base, npx, tip = int(api.rpc(chain, "eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16), api.native_usd(chain) or 0, max(1, int(api.fees(chain, limits)[1] * TIP_PART))
    top0 = int(base * TOP_BASE) + tip
    never = [{"type": "storage", "params": {"address": to, "slot": "0x0", "op": "<=", "value": "0x1", "mask": hex(MASK160)}}, {"type": "storage", "params": {"address": to, "slot": "0x0", "op": ">=", "value": hex(1 << 255)}}]

    def go(why, life, k=0.0):      # k：置き換える時の、値段の倍率
        top, more = (int(top0 * k) + 1, int(tip * k) + 1) if k else (top0, tip)
        p = {"unit": unit, "chain": chain, "why": "口の確かめ：" + why, "at": time.time(), "to": api.OWNER, "data": "0x", "gas": 21_000, "top": top, "tip": more, "usd": 0.0, "npx": npx, "moved": False, "ms": {},
             "worst": 21_000 * top / 1e18 * npx + L1_USD, "life": life, "conds": lambda until: [*never, {"type": "block_number", "params": {"op": "<=", "value": hex(until)}}]}
        try:
            open_.append(place(api, p, signer_fn(), limits))
        except Exception as e:  # noqa: BLE001
            rows.append({"at": api.jst(), "why": p["why"], "error": str(e)[:200]})

    def end():
        while open_:
            x = open_.pop(0)
            rows.append({k: v for k, v in close(api, x, watch(api, x)[0]).items() if k != "_"})
    go("1 本目", DOOR_LIFE[0])
    go("待っている 1 本を置き換える", DOOR_LIFE[1], BUMP)
    end()
    go("切れた後に、同じ番号で", DOOR_LIFE[2])
    end()
    good = len(rows) == 3 and all(r.get("status") == "expired" and not r.get("counted") for r in rows)
    bad = any(r.get("status") in ("0x0", "0x1") or r.get("counted") for r in rows)
    _ARM["door"] = {"day": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "v": VERSION[:16], "passed": VERSION[:16] if good else "" if bad else door(api).get("passed", ""), "rows": rows}
    keep(api, lambda old: {"door": _ARM["door"]})
    return rows


def tick(api, signer_fn):
    """練習の番（ai_live の _practice_loop が 45 秒ごとに呼ぶ）。静かな時だけ、PRACTICE_SEC ごとに練習し、1 日 1 回（と、この部品が変わった後）に口を確かめる。"""
    now, reviewed, limits = time.time(), api._reviewed(), api.load_limits()
    for unit, chain in WAITS.items():
        to = (api.jload(api.REG, {}).get(unit) or {}).get(chain)
        if not to or now - _ARM["tried"] < PRACTICE_SEC or stop_now(api, chain) or waiting(chain) or api.moon_running(now) or api._hot(api.board(), unit, now) or api.alarm(chain, now):
            continue
        _ARM["tried"] = now
        practice(api, unit, to, api.practice_input_of(unit, "practice_wait"), limits)
        d = door(api)
        if unit not in reviewed or "sha256:" + VERSION not in str(reviewed.get("_comet_wait", "")) or (d.get("day"), d.get("passed")) == (datetime.now(timezone.utc).strftime("%Y-%m-%d"), VERSION[:16]):
            continue
        with _LOCK:      # 確かめと本物を重ねない
            if _ARM["th"] is not None and _ARM["th"].is_alive():
                continue
            _ARM["testing"] = True
        try:
            door_test(api, unit, to, signer_fn, limits)
        finally:
            _ARM["testing"] = False
