"""12-18：DefiLlama のプロトコルを 1 チェーンずつ RPC で確かめる係（tools/llama_survey.py）。ネットに出ない。"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("llama_survey", ROOT / "tools/llama_survey.py")
ls = importlib.util.module_from_spec(_s)
_s.loader.exec_module(ls)

PROTO = "0x" + "a1" * 20
SENDER = "0x" + "b2" * 20
BOTC = "0x" + "c3" * 20
TOKEN = "0x" + "d4" * 20


def pad(a):
    return "0x" + "0" * 24 + a[2:]


class FakeRpc:
    def __init__(self, *_):
        self.stats = {"calls": 0, "errors": 0}

    def call(self, method, params, timeout=25):
        self.stats["calls"] += 1
        if method == "eth_chainId":
            return None                                # 偽の RPC は chainId を名乗らない（確かめを飛ばす）
        if method == "eth_blockNumber":
            return hex(10_000)
        if method == "eth_call":                       # decimals()：共通の USDC（f6）だけトークン
            return "0x" + "0" * 62 + "06" if params[0]["to"] == "0x" + "f6" * 20 else "0x"
        if method == "eth_getCode":
            return "0x" if params[0] == "0x" + "e5" * 20 else "0x6080"
        if method == "eth_getTransactionByHash":
            return {"from": SENDER, "to": BOTC, "input": "0x12345678aa", "gasPrice": "0x1"}
        if method == "eth_getTransactionReceipt":
            return {"gasUsed": "0x5", "effectiveGasPrice": "0x2",
                    "logs": [{"address": TOKEN, "topics": [ls.T_TRANSFER, pad(PROTO), pad(BOTC)], "data": hex(700)}]}
        raise AssertionError(method)

    def logs(self, address, frm, to, depth=0):
        assert to - frm == 2000
        return [{"topics": [ls.EVENT_NAMES and "0xa4946ede45d0c6f06a0f5ce92c9ad3b4751452d2fe0e25010783bcab57a67e41"],
                 "transactionHash": h} for h in ("0x01", "0x02", "0x03")]


def fetch(url):
    m = url.rsplit("/", 2)[-2]
    if m.startswith("p") and m[1:].isdigit():          # p0・p1・p2：プロトコルごとに別の契約＋共通の USDC
        return f"x = '0x{m[1:] * 40}'; usdc = '0x{'f6' * 20}'"
    if url.endswith("foo/index.js"):
        return f"const c = require('./config')\nmodule.exports = {{ base: '{PROTO}', dead: '0x{'e5' * 20}' }}"
    if url.endswith("foo/config.js"):
        return f"module.exports = '{PROTO}'"
    raise OSError(url)


def test_adapter_addresses_follow_local_require_and_dedupe():
    addrs, why = ls.adapter_addresses("foo/index.js", fetch)
    assert why == "ok" and addrs == [PROTO, "0x" + "e5" * 20]
    assert ls.adapter_addresses(None, fetch) == ([], "no_module")
    assert ls.adapter_addresses("bar/index.js", fetch)[1] == "adapter_unreadable"


def test_protocols_on_skips_legal_ng_and_sorts_by_chain_tvl():
    ps = [{"slug": "a", "chains": ["Base"], "category": "Lending", "chainTvls": {"Base": 5}, "module": "a.js"},
          {"slug": "b", "chains": ["Base"], "category": "Dexs", "chainTvls": {"Base": 9}, "module": "b.js"},
          {"slug": "p", "chains": ["Base"], "category": "Prediction Market", "chainTvls": {"Base": 99}},
          {"slug": "m", "chains": ["Base"], "category": "Privacy", "chainTvls": {"Base": 99}},
          {"slug": "x", "chains": ["Ethereum"], "category": "Dexs", "chainTvls": {"Ethereum": 1}}]
    keep, skipped = ls.protocols_on(ps, "Base")
    assert [k["slug"] for k in keep] == ["b", "a"] and skipped == 2


def test_survey_protocol_finds_receive_only_repeat_sender_via_rpc():
    r = ls.survey_protocol(FakeRpc(), 10_000, {"slug": "foo", "module": "foo/index.js"}, fetch)
    assert r["contracts_live"] == [PROTO]                  # eth_getCode で契約があるものだけ
    assert r["events"] == {"Liquidate(morpho)": 3} and r["txs_read"] == 3
    c = r["earner_candidates"][0]
    assert c["from"] == SENDER and c["txs"] == 3 and c["tokens_in"] == [TOKEN] and c["selector"] == "0x12345678"
    assert r["senders"][0]["tokens_net"] == {TOKEN: "2100"} and r["senders"][0]["gas_wei"] == 30
    assert r["reason"] == "candidates"


def test_step_walks_chain_then_next_and_writes_index(tmp_path):
    chains = [{"name": "Base", "chainId": 8453, "tvl": 70}, {"name": "Solana", "chainId": None, "tvl": 999},
              {"name": "Ink", "chainId": 57073, "tvl": 30}]
    protos = [{"slug": f"p{i}", "name": f"p{i}", "chains": ["Base"], "category": "Dexs", "chainTvls": {"Base": 10 - i},
               "module": f"p{i + 1}/index.js"} for i in range(3)]
    kw = dict(chains_data=chains, protocols_data=protos, fetch=fetch, rpc_factory=lambda n, u: FakeRpc(), max_protocols=2,
              rankings=lambda n: None)
    d1 = ls.step(tmp_path, **kw)
    assert d1["chain"] == "Base" and d1["protocols_seen"] == 2 and not d1["finished"]
    d2 = ls.step(tmp_path, **kw)
    assert d2["protocols_seen"] == 3 and d2["finished"] and len(d2["protocols"]) == 3
    idx = json.loads((tmp_path / "data/llama_survey/index.json").read_text())
    assert idx["chains_total"] == 3 and idx["chains_surveyable"] == 2 and idx["chains_done_this_round"] == 2   # Solana は一覧だけ
    assert idx["next_chain"] == "Ink" and idx["not_surveyable"][0]["chain"] == "Solana"
    assert idx["tvl_share_done"] == round(1069 / 1099, 4) and idx["protocols_with_candidates"] == 3
    d3 = ls.step(tmp_path, **kw)                          # Ink はプロトコル 0 → 一巡して round 2 へ
    assert d3["chain"] == "Ink" and d3["finished"]
    st = json.loads((tmp_path / "data/llama_survey/state.json").read_text())
    assert set(st["done"]) == {"Solana", "Base", "Ink"} and st["current"] is None
    d4 = ls.step(tmp_path, **kw)
    assert d4["chain"] == "Base" and d4["round"] == 2


def test_shared_token_addresses_are_not_read(tmp_path):
    chains = [{"name": "Base", "chainId": 8453, "tvl": 1}]
    protos = [{"slug": f"p{i}", "name": f"p{i}", "chains": ["Base"], "category": "Dexs", "chainTvls": {"Base": 10 - i},
               "module": f"p{i + 1}/index.js"} for i in range(2)]
    d = ls.step(tmp_path, chains_data=chains, protocols_data=protos, fetch=fetch, rpc_factory=lambda n, u: FakeRpc(),
                rankings=lambda n: None)
    for row in d["protocols"]:
        r = row["parts"][0]
        assert r["shared_skipped"] == 1 and "0x" + "f6" * 20 not in r["contracts_live"] and len(r["contracts_live"]) == 1


def test_shared_non_token_contract_is_still_read(tmp_path):
    """Morpho Blue 本体のように、複数のアダプタに出るがトークンでない契約は外さない。"""
    def fetch2(url):
        return f"core = '{PROTO}'"
    chains = [{"name": "Base", "chainId": 8453, "tvl": 1}]
    protos = [{"slug": f"q{i}", "name": f"q{i}", "chains": ["Base"], "category": "Lending", "chainTvls": {"Base": 5 - i},
               "module": f"q{i}/index.js"} for i in range(2)]
    d = ls.step(tmp_path, chains_data=chains, protocols_data=protos, fetch=fetch2, rpc_factory=lambda n, u: FakeRpc(),
                rankings=lambda n: None)
    assert all(r["parts"][0]["contracts_live"] == [PROTO] and r["parts"][0]["shared_skipped"] == 0 for r in d["protocols"])


def test_all_chains_keeps_every_llama_chain_and_fills_chain_id_from_chainlist():
    names = ["Ethereum", "MemeCore", "Arweave", "Reef"]
    cfg = {"Ethereum": {"chainId": 1, "categories": ["EVM"]}, "Reef": {"categories": ["EVM"]}, "Arweave": {}}
    v2 = [{"name": "Ethereum", "chainId": 1, "tvl": 5}]
    cl = [{"name": "MemeCore Mainnet", "shortName": "m", "chain": "M", "chainId": 4352}]
    cs = {c["name"]: c for c in ls.all_chains(names, cfg, v2, cl)}
    assert len(cs) == 4
    assert cs["Ethereum"]["chainId"] == 1 and cs["Ethereum"]["id_source"] == "defillama"
    assert cs["MemeCore"]["chainId"] == 4352 and cs["MemeCore"]["id_source"] == "chainlist"
    assert cs["Arweave"]["reason"] == "not_evm" and cs["Reef"]["reason"] == "evm_no_chain_id"


def test_chain_id_mismatch_is_recorded_not_surveyed(tmp_path):
    class Wrong(FakeRpc):
        def call(self, method, params, timeout=25):
            return hex(999) if method == "eth_chainId" else super().call(method, params, timeout)
    chains = [{"name": "Base", "chainId": 8453, "tvl": 1}]
    protos = [{"slug": "p0", "chains": ["Base"], "category": "Dexs", "chainTvls": {"Base": 1}, "module": "p1/index.js"}]
    d = ls.step(tmp_path, chains_data=chains, protocols_data=protos, fetch=fetch, rpc_factory=lambda n, u: Wrong(),
                rankings=lambda n: None)
    assert d["finished"] and d["protocols"][-1]["reason"] == "chain_id_mismatch"


def test_same_chain_id_is_surveyed_once():
    names = ["Ontology", "OntologyEVM"]
    v2 = [{"name": "OntologyEVM", "chainId": 58, "tvl": 1}, {"name": "Ontology", "tvl": 9}]
    cl = [{"name": "Ontology", "chainId": 58}]
    cs = {c["name"]: c for c in ls.all_chains(names, {}, v2, cl)}
    assert cs["OntologyEVM"]["chainId"] == 58
    assert cs["Ontology"]["chainId"] is None and cs["Ontology"]["reason"] == "same_chain_id" and cs["Ontology"]["same_as"] == "OntologyEVM"


def test_ranking_rows_follows_cursor_until_done():
    pages = {None: {"rows": [{"id": "1"}] * 100, "hasMore": True, "nextCursor": "c1", "snapshot": "s"},
             "c1": {"rows": [{"id": "2"}] * 79, "hasMore": False}}
    rows = ls.ranking_rows("Arbitrum", get=lambda q: pages[q.get("cursor")])
    assert len(rows) == 179
    assert ls.ranking_rows("X", get=lambda q: (_ for _ in ()).throw(OSError("403"))) is None


def test_page_rows_keep_every_row_and_split_parents_into_children(tmp_path):
    """ページの一覧の行数を落とさない：親は子を調べ、法的に NG・アダプタ無しも理由つきで行に残る。"""
    protos = [{"id": "11", "slug": "spark-savings", "module": "p1/index.js", "category": "Yield"},
              {"id": "12", "slug": "sparklend", "module": "p2/index.js", "category": "Lending"},
              {"id": "13", "slug": "poly", "category": "Prediction Market"}]
    rows = [{"id": "parent#spark", "slug": "spark", "name": "Spark", "rank": 1, "tvl": {"default": {"tvl": 9}},
             "childProtocols": [{"id": "11", "slug": "spark-savings", "category": "Yield"}, {"id": "12", "slug": "sparklend"}]},
            {"id": "13", "slug": "poly", "name": "Poly", "rank": 2, "category": "Prediction Market", "tvl": {}},
            {"id": "99", "slug": "fees-only", "name": "FeesOnly", "rank": 3, "category": "Dexs", "tvl": {}}]
    chains = [{"name": "Arbitrum", "chainId": 42161, "tvl": 5}]
    d = ls.step(tmp_path, chains_data=chains, protocols_data=protos, fetch=fetch, rpc_factory=lambda n, u: FakeRpc(),
                rankings=lambda n: rows)
    assert d["list_source"] == "rankings" and d["protocols_total"] == 3 and len(d["protocols"]) == 3
    spark, poly, fees = d["protocols"]
    assert spark["tvl_chain"] == 9 and [p["slug"] for p in spark["parts"]] == ["spark-savings", "sparklend"]
    assert spark["reason"] == "candidates" and spark["earner_candidates"][0]["part"] == "spark-savings"
    assert poly["reason"] == "legal_no_touch" and poly["parts"][0].get("contracts_live") is None    # 契約を読まない
    assert fees["reason"] == "no_module"


def test_non_evm_chain_gets_full_list_with_reason(tmp_path):
    chains = [{"name": "Arweave", "chainId": None, "tvl": 3}, {"name": "Base", "chainId": 8453, "tvl": 1}]
    rows = {"Arweave": [{"id": "5", "slug": "a", "name": "A"}], "Base": []}
    d = ls.step(tmp_path, chains_data=chains, protocols_data=[], fetch=fetch, rpc_factory=lambda n, u: FakeRpc(),
                rankings=lambda n: rows[n])
    assert d["chain"] == "Base"
    ar = json.loads((tmp_path / "data/llama_survey/arweave.json").read_text())
    assert ar["reason"] == "not_evm" and ar["protocols_total"] == 1 and ar["protocols"][0]["reason"] == "not_evm"


def test_shrunk_list_does_not_finish_chain_and_cut_chain_is_resumed(tmp_path):
    """12-19 19:00 JST の BSC：一覧が 0 行で返った回に 180/1,227 行で「済み」になった。済みにせず、切れた分は続きから戻す。"""
    chains = [{"name": "Base", "chainId": 8453, "tvl": 70}, {"name": "Ink", "chainId": 57073, "tvl": 30}]
    protos = [{"slug": f"p{i}", "name": f"p{i}", "chains": ["Base"], "category": "Dexs", "chainTvls": {"Base": 10 - i},
               "module": f"p{i + 1}/index.js"} for i in range(3)]
    kw = dict(chains_data=chains, fetch=fetch, rpc_factory=lambda n, u: FakeRpc(), max_protocols=2, rankings=lambda n: None)
    d1 = ls.step(tmp_path, protocols_data=protos, **kw)
    assert d1["protocols_seen"] == 2 and not d1["finished"]
    d2 = ls.step(tmp_path, protocols_data=[], **kw)          # 一覧が空で返る
    assert d2["reason"] == "list_shrunk" and not d2["finished"]
    sp = tmp_path / "data/llama_survey/state.json"
    st = json.loads(sp.read_text())
    assert st["current"] == "Base" and st["offset"] == 2 and "Base" not in st["done"]
    # 前の版が切れたまま済みにした形を作る
    fp = tmp_path / "data/llama_survey/base.json"
    doc = json.loads(fp.read_text())
    doc.update(protocols_total=0, finished=True)
    fp.write_text(json.dumps(doc))
    st["done"]["Base"] = {"round": st["round"], "at": 1, "rows": 0, "result": "surveyed"}
    st["current"], st["offset"] = None, 0
    sp.write_text(json.dumps(st))
    d3 = ls.step(tmp_path, protocols_data=protos, **kw)
    assert d3["chain"] == "Base" and d3["protocols_seen"] == 3 and d3["finished"] and len(d3["protocols"]) == 3


def test_timed_out_row_is_not_counted_as_seen(tmp_path, monkeypatch):
    """12-19 19:15 JST の Arbitrum：時間切れの 8 行が理由の無い error で「見た」ことになった。止めて次の回にその行からやり直す。"""
    import time as _t
    chains = [{"name": "Base", "chainId": 8453, "tvl": 1}]
    protos = [{"slug": f"p{i}", "name": f"p{i}", "chains": ["Base"], "category": "Dexs", "chainTvls": {"Base": 10 - i},
               "module": f"p{i + 1}/index.js"} for i in range(3)]
    real = ls.survey_row
    slow = {"p1"}

    def row_fn(rpc, head, row, *a):
        if row["slug"] in slow:
            _t.sleep(2.5)
        return real(rpc, head, row, *a)
    monkeypatch.setattr(ls, "survey_row", row_fn)
    kw = dict(chains_data=chains, protocols_data=protos, fetch=fetch, rpc_factory=lambda n, u: FakeRpc(),
              rankings=lambda n: None, deadline=1)
    d1 = ls.step(tmp_path, **kw)
    assert d1["protocols_seen"] == 1 and not d1["finished"] and [r["slug"] for r in d1["protocols"]] == ["p0"]
    d2 = ls.step(tmp_path, **kw)                          # p1 が回の最初でまた時間切れ → timeout と書いて進む
    assert d2["protocols_seen"] == 3 and d2["finished"]
    assert [(r["slug"], r.get("error")) for r in d2["protocols"]][1] == ("p1", "timeout")


def test_step_does_not_wait_for_cut_rows(tmp_path, monkeypatch):
    """P98（12-19 22:40 meta）：打ち切った行の仕事を with の出口で待つと systemd の 900 秒で殺され、結果も位置も書かれなかった。"""
    import time as _t
    chains = [{"name": "Base", "chainId": 8453, "tvl": 1}]
    protos = [{"slug": f"p{i}", "name": f"p{i}", "chains": ["Base"], "category": "Dexs", "chainTvls": {"Base": 10 - i},
               "module": f"p{i + 1}/index.js"} for i in range(3)]
    real = ls.survey_row

    def row_fn(rpc, head, row, *a):
        if row["slug"] == "p1":
            _t.sleep(6)
        return real(rpc, head, row, *a)
    monkeypatch.setattr(ls, "survey_row", row_fn)
    t0 = _t.time()
    d = ls.step(tmp_path, chains_data=chains, protocols_data=protos, fetch=fetch, rpc_factory=lambda n, u: FakeRpc(),
                rankings=lambda n: None, deadline=1)
    assert _t.time() - t0 < 4
    assert d["protocols_seen"] == 1 and (tmp_path / "data" / "llama_survey" / "state.json").exists()


def test_robinhood_uses_relay_name_and_renamed_chain_is_redone(tmp_path):
    """12-20 scout：Robinhood Chain（4663）は中継名 robinhood。前の名前（robinhoodchain）で済みにしたチェーンは調べ直す。"""
    assert ls._pick_relay({"chainId": 4663, "name": "Robinhood Chain"}, {}, {})[0] == "robinhood"
    chains = [{"name": "Robinhood Chain", "chainId": 4663, "tvl": 70}, {"name": "Ink", "chainId": 57073, "tvl": 30}]
    protos = [{"slug": "p0", "name": "p0", "chains": ["Robinhood Chain"], "category": "Dexs",
               "chainTvls": {"Robinhood Chain": 10}, "module": "p1/index.js"}]
    seen = []
    kw = dict(chains_data=chains, protocols_data=protos, fetch=fetch, max_protocols=5, rankings=lambda n: None,
              rpc_factory=lambda n, u: (seen.append(n), FakeRpc())[1])
    out = tmp_path / "data/llama_survey"
    out.mkdir(parents=True)
    (out / "robinhoodchain.json").write_text("{}")
    (out / "state.json").write_text(json.dumps({"round": 1, "current": None, "offset": 0, "done": {
        "Robinhood Chain": {"round": 1, "at": 1, "rows": 1, "result": "chain_unreachable"}}}))
    d = ls.step(tmp_path, **kw)
    assert d["chain"] == "Robinhood Chain" and seen[0] == "robinhood" and (out / "robinhood.json").exists()


def test_hyperliquid_l1_maps_to_hyperevm():
    """12-20 scout：DefiLlama の「Hyperliquid L1」は chainId が無く evm_no_chain_id だった。HyperEVM（999、中継名 hyperevm）で引く。"""
    cs = ls.all_chains(["Hyperliquid L1"], {"Hyperliquid L1": {"categories": ["EVM"]}}, [], [])
    assert cs[0]["chainId"] == 999 and cs[0]["reason"] is None and cs[0]["id_source"] == "alias"
    assert ls._pick_relay(cs[0], {}, {})[0] == "hyperevm"
