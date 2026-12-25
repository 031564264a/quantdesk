"""12-24 23:50 判定役：Moonwell（Optimism）の古い借り手の見落とし・Venus（Arbitrum）の審査・止めた単位。"""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name + "_j2350", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def _res():
    return {"fail_kind": {}, "errors": 0}


def test_moonwell_op_reads_past_the_old_floor(monkeypatch):
    """前の上限（130 万ブロック）で読み終わっていた state からも、続きを古い方へ読む。広すぎると断られたら幅を半分にする。"""
    u = _load("fb_liq_moonwell_op")
    head, asked = 161_262_107, []
    monkeypatch.setattr(u, "get_logs", lambda ms, f, t: asked.append((f, t)) or [])
    st = {"markets": {A(1): A(2)}, "fwd": head + 1, "back": 159_782_123, "back_floor": 159_782_123}
    u.scan(st, head, _res())
    assert asked[0] == (159_782_123 - u.BACK_CHUNK, 159_782_122) and len(asked) == u.BACK_CHUNKS
    assert st["back"] == 159_782_123 - u.BACK_CHUNKS * u.BACK_CHUNK and st["back_floor"] == head + 1 - u.BACK_MAX

    def refuse(ms, f, t):
        raise u.RpcError({"message": "block range is too large"})
    monkeypatch.setattr(u, "get_logs", refuse)
    st["back_t"], before = 0, st["back"]
    u.scan(st, head, _res())
    assert st["back"] == before and st["back_chunk"] == u.BACK_CHUNK // 2


def test_moonwell_op_does_not_read_everyone_every_time(monkeypatch):
    """割れそうな人・初めての人は毎回。余裕のある人は順ぐり。飛ばしている人も「不足あり」のまま。"""
    u = _load("fb_liq_moonwell_op")
    safe, thin, new, dust = [A(1000 + i) for i in range(1000)], A(1), A(2), A(3)
    st = {"borrowers": {b: 1 for b in safe + [thin, new, dust]}, "debt": {**{b: 100.0 for b in safe}, thin: 100.0},
          "room": {**{b: 90.0 for b in safe}, thin: 5.0, dust: -3.0}, "skip": {dust: 9e18}}
    seen = []

    def mc(calls):
        seen.append(["0x" + bytes(c[1])[-20:].hex() for c in calls])
        return [(True, u.encode(["uint256"] * 3, [0, 0, 7 * 10 ** 18] if b == new else [0, 90 * 10 ** 18, 0])) for b in seen[-1]]
    monkeypatch.setattr(u, "multicall", mc)
    out, info = u.shortfalls(st, {}), {}
    assert {thin, new} <= set(seen[0]) and len(seen[0]) == 2 + u.SWEEP_CHUNKS * u.MC_CHUNK
    assert dict(out) == {new: 7 * 10 ** 18, dust: 3.0}
    u.shortfalls(st, info)
    assert not set(seen[0]) & set(seen[1]) - {new} and info["hot"] == 1      # 2 回目は、割れている人と、まだ読んでいない人


def test_venus_arb_review_names_the_contract():
    rev = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    a, b = ((ROOT / "bots" / n / "live" / "Contract.sol").read_bytes().replace(b"\r\n", b"\n") for n in ("fb_liq_venus_arb", "fb_liq_venus_zksync"))
    assert a == b and "sha256:" + hashlib.sha256(a).hexdigest() in rev["fb_liq_venus_arb"]
    # 載せないと決めたもの（理由は notes/judge/review_queue.md）。載せるときはこの行を消す（fb_keeper_powercity_pls は 12-25 06:30 に判定役が載せたので外した）
    assert not {"fb_keeper_felix_hyperevm", "fb_keeper_nerite_arb", "fb_keeper_quill_scroll", "fb_keeper_stabilize_avax", "fb_liq_aave3_monad"} & set(rev)


def test_loop_poly_is_stopped():
    """受領書の合計がマイナス（−1.834 ドル）で止めた。戻すときは、審査の行・DISABLED・この行を一緒に直す。"""
    assert (ROOT / "bots" / "fb_liq_aave2_loop_poly" / "DISABLED").exists()
    assert "fb_liq_aave2_loop_poly" not in json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
