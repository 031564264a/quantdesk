import importlib.util
import json
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "bots" / "u_event_ledger" / "unit.py"
spec = importlib.util.spec_from_file_location("u_event_ledger", P)
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)

T_AAVE = u.kec("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
HEAD = 1_000_000


def fake_rpc(or_ok=True, calls=None):
    def rpc(chain, method, params, timeout=25):
        if calls is not None:
            calls.append(method)
        if method == "eth_blockNumber":
            return hex(HEAD)
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(1_800_000_000 + int(params[0], 16) * 2)}
        if method == "eth_getTransactionByHash":
            return {"from": "0x" + "F1" * 20, "to": "0x" + "C0" * 20}
        if method == "eth_getLogs":
            f = params[0]
            frm, to = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            if to - frm > 5000:
                raise RuntimeError("block range too large")
            tps = f["topics"][0]
            is_or = isinstance(tps, list)
            if is_or and not or_ok:
                return []
            if T_AAVE in (tps if is_or else [tps]):
                return [{"address": "0x" + "AA" * 20, "topics": [T_AAVE], "blockNumber": hex(b), "transactionHash": f"0x{b:064x}", "logIndex": "0x1"}
                        for b in range(frm, to + 1) if b % 1000 == 0]
            return []
        raise AssertionError(method)
    return rpc


def run(tmp_path, monkeypatch, or_ok, steps=6):
    calls = []
    monkeypatch.setattr(u, "rpc", fake_rpc(or_ok, calls))
    monkeypatch.setattr(u, "relay_chains", lambda: ["base"])
    monkeypatch.setattr(u, "DB", tmp_path / "l.db")
    monkeypatch.setattr(u, "EXPORT", tmp_path / "export.json")
    st, out = {}, {}
    for _ in range(steps):
        st["export_at"] = 0
        out = u.step(st)
    return st, out, calls


def test_topics_are_distinct_and_known():
    assert len(u.TOPIC) == len(u.SIGS)
    assert T_AAVE == "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"


def test_accumulates_backfills_and_enriches(tmp_path, monkeypatch):
    st, out, _ = run(tmp_path, monkeypatch, or_ok=True)
    c = st["cur"]["base"]
    assert c["lo"] < HEAD - 300 - 2000 and c["hi"] == HEAD + 1         # 後ろへ進み、前は最新まで
    assert out["events"] >= 3 and out["sources"] == 1 and out["enriched"] >= 0
    rep = json.loads((tmp_path / "export.json").read_text())
    top = rep["top"][0]
    assert top["sig"] == "aave" and top["kind"] == "liquidation" and top["actors"] == 1 and top["top"][0]["from"] == "0x" + "f1" * 20
    assert json.dumps(st)                                               # runner が state.json に保存できる
    n1 = out["events"]
    st["export_at"] = 0
    out2 = u.step(st)
    assert out2["events"] >= n1                                         # 消えない（蓄積）


def test_or_query_only_when_verified(tmp_path, monkeypatch):
    st, _, calls = run(tmp_path, monkeypatch, or_ok=False)
    assert st["cur"]["base"]["or"] is False
    st2, _, calls2 = run(tmp_path / "b", monkeypatch, or_ok=True) if (tmp_path / "b").mkdir() is None else (None, None, None)
    assert st2["cur"]["base"]["or"] is True
    assert calls2.count("eth_getLogs") < calls.count("eth_getLogs")    # 確かめたチェーンは 1 回の問い合わせで済む


def test_range_refusal_halves_chunk(tmp_path, monkeypatch):
    st, out, _ = run(tmp_path, monkeypatch, or_ok=True, steps=8)
    assert u.CHUNK_MIN <= st["cur"]["base"]["chunk"] <= 8000           # 5000 超は断られる → 半分に戻る
    assert st["cur"]["base"].get("fails", 0) >= 1


def test_flash_borrowers_from_topic(tmp_path, monkeypatch):
    t_flash = u.kec("FlashLoan(address,address,uint256)")
    borrower = "0x" + "00" * 12 + "b0" * 20

    def rpc(chain, method, params, timeout=25):
        if method == "eth_blockNumber":
            return hex(HEAD)
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(1_800_000_000 + int(params[0], 16) * 2)}
        if method == "eth_getLogs":
            f = params[0]
            tps = f["topics"][0]
            if t_flash in (tps if isinstance(tps, list) else [tps]) and int(f["toBlock"], 16) >= HEAD - 1:
                return [{"address": "0x" + "bb" * 20, "topics": [t_flash, borrower, borrower], "blockNumber": hex(HEAD - 1),
                         "transactionHash": "0x" + "ab" * 32, "logIndex": "0x2"}]
            return []
        raise AssertionError(method)        # 借り手は topics から分かるので、取引の問い合わせは起きない
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "relay_chains", lambda: ["base"])
    monkeypatch.setattr(u, "DB", tmp_path / "l.db")
    monkeypatch.setattr(u, "EXPORT", tmp_path / "export.json")
    out = u.step({})
    rep = json.loads((tmp_path / "export.json").read_text())
    assert out["flash_events"] == 1 and rep["flash_borrowers"][0]["borrower"] == "0x" + "b0" * 20
    assert rep["flash_borrowers"][0]["via"] == "flash_morpho" and rep["sources"] == 0


def test_migrates_flash_rows_to_aggregate(tmp_path, monkeypatch):
    import sqlite3
    monkeypatch.setattr(u, "DB", tmp_path / "old.db")
    c = sqlite3.connect(tmp_path / "old.db")
    c.execute("CREATE TABLE ev(chain TEXT, addr TEXT, sig TEXT, block INTEGER, ts INTEGER, tx TEXT, li INTEGER, who TEXT, PRIMARY KEY(chain, tx, li))")
    for i in range(5):
        c.execute("INSERT INTO ev VALUES('gnosis','0xl','flash_aave_v3',?,?,?,0,'0xbot')", (i, 86400 * 100 + i, f"0x{i}"))
    c.execute("INSERT INTO ev VALUES('base','0xp','aave',1,1,'0xliq',0,NULL)")
    c.commit()
    c.close()
    con = u.db()
    assert con.execute("SELECT COUNT(*) FROM ev").fetchone()[0] == 1
    assert con.execute("SELECT chain, who, day, n FROM flash").fetchall() == [("gnosis", "0xbot", 100, 5)]


def test_size_of_each_liquidation_is_kept(tmp_path, monkeypatch):
    """12-23：件数では見えない「1 回の大きさ」。Flare の Morpho は 7 日で 3 件だが、100 日の返済は約 382 万ドルだった。"""
    monkeypatch.setattr(u, "DB", tmp_path / "s.db")
    monkeypatch.setattr(u, "EXPORT", tmp_path / "s.json")
    w = lambda *v: "0x" + "".join(f"{x:064x}" for x in v)  # noqa: E731
    morpho = u.kec("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)")
    comp = u.kec("LiquidateBorrow(address,address,uint256,address,uint256)")
    mid, a32 = "0x" + "2f" * 32, "0x" + "0" * 24 + "ab" * 20
    lg = lambda i, tps, data, addr="0x" + "F4" * 20: {"address": addr, "topics": tps, "data": data, "blockNumber": hex(HEAD - i), "transactionHash": f"0x{i:064x}", "logIndex": "0x0"}  # noqa: E731
    con = u.db()
    logs = [lg(1, [morpho, mid, a32, a32], w(5_000_000, 0, 0, 0, 0)), lg(2, [morpho, mid, a32, a32], w(189_485_554_000, 0, 0, 0, 0)),
            lg(3, [T_AAVE, a32, "0x" + "0" * 24 + "cd" * 20, a32], w(7, 8, 1, 0), "0x" + "A1" * 20), lg(4, [comp], w(1, 2, 33, 4, 5), "0x" + "C2" * 20),
            lg(5, [morpho, mid, a32, a32], "0x", "0x" + "BB" * 20)]           # 中身の無いログは、大きさ無しで件数にだけ入る
    assert u.store(con, "flr", logs, HEAD, 2.0, 1_800_000_000) == 5
    top = {r["addr"]: r for r in u.export(con, 1_800_000_000)["top"]}
    m = top["0x" + "f4" * 20]
    assert m["size"] == [{"tok": mid, "n": 2, "sum_raw": 189_490_554_000.0, "max_raw": 189_485_554_000.0, "max_tx": f"0x{2:064x}"}] and m["n"] == 2
    assert top["0x" + "a1" * 20]["size"][0]["tok"] == "0x" + "cd" * 20 and top["0x" + "a1" * 20]["size"][0]["sum_raw"] == 7
    assert top["0x" + "c2" * 20]["size"][0]["sum_raw"] == 33 and top["0x" + "bb" * 20]["size"] == [] and top["0x" + "bb" * 20]["n"] == 1


def test_old_database_gets_the_new_columns(tmp_path, monkeypatch):
    import sqlite3
    monkeypatch.setattr(u, "DB", tmp_path / "old.db")
    c = sqlite3.connect(tmp_path / "old.db")
    c.execute("CREATE TABLE ev(chain TEXT, addr TEXT, sig TEXT, block INTEGER, ts INTEGER, tx TEXT, li INTEGER, who TEXT, PRIMARY KEY(chain, tx, li))")
    c.execute("INSERT INTO ev VALUES('base','0xp','aave',1,1,'0xliq',0,NULL)")
    c.commit()
    c.close()
    con = u.db()
    assert con.execute("SELECT chain, tx, amt, tok FROM ev").fetchall() == [("base", "0xliq", None, None)]      # 前にためた行はそのまま残る
    con.close()
    u.db().close()                                                                                            # 2 回目に開いても壊れない
