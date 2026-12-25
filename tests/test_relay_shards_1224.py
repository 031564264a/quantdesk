"""12-24 オーナー指示「中継を複数プロセスに分けて」：チェーンごとに担当の係を分け、入口（8545）はそのまま。"""
import json
import socket
import threading
import time
import urllib.request
from collections import defaultdict

import pytest

from quantdesk.agentdesk import rpc_relay as R


def free_port(n=1):
    for _ in range(50):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        s.close()
        try:
            for i in range(n):
                t = socket.socket()
                t.bind(("127.0.0.1", p + i))
                t.close()
            return p
        except OSError:
            continue
    raise RuntimeError("no port")


class FakeRouter:
    def __init__(self, tag):
        self.tag, self.callers, self.seen = tag, defaultdict(int), []

    def call(self, lane, chain, method, params, send, fresh=False, time_at=None):
        self.seen.append((lane, chain, method, fresh))
        return {"jsonrpc": "2.0", "result": f"{self.tag}:{chain}:{method}"}

    def stats(self):
        return {"providers": [{"name": f"p_{self.tag}", "chains": ["x"] if self.tag != "w1" else ["base"], "calls": len(self.seen)}],
                "callers": {f"{c}:{l}:{n}": v for (c, l, n), v in self.callers.items()}, "chains": [], "live_send": {},
                "handler_ms": R.handler_ms_stats(), "join_miss": 0, "usage": {"live:p": len(self.seen)}}


def post(port, path, body, headers=None, timeout=10):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **(headers or {})})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


def wait_for(fn, sec=15):
    t = time.time()
    while time.time() - t < sec:
        try:
            if fn():
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.1)
    return False


def test_which_shard_owns_a_chain():
    pin = {"polygon": 0, "base": 1, "bsc": 3, "bad": 9, "worse": "1"}
    assert R.shard_of("polygon", 3, pin) == 0 and R.shard_of("base", 3, pin) == 1 and R.shard_of("bsc", 3, pin) == 3
    for c in ("bad", "worse", "mantle", "kava", "sei", "0g", "kaia-mainnet"):      # 書いていない・おかしい番号は、名前から決まる係（1〜3）。いつも同じ
        assert 1 <= R.shard_of(c, 3, pin) <= 3 and R.shard_of(c, 3, pin) == R.shard_of(c, 3, pin)
    assert len({R.shard_of(f"chain{i}", 3, {}) for i in range(60)}) == 3          # 3 つに散る
    assert R.shard_of("base", 0, pin) == 0                                        # 係 0 個＝前の 1 プロセス


def test_requests_go_to_the_owner_and_come_back(monkeypatch):
    port = free_port(3)
    routers = {"p": FakeRouter("p"), "w1": FakeRouter("w1"), "w2": FakeRouter("w2")}
    order = iter(["w1", "w2", "p"])
    monkeypatch.setattr(R, "build_router", lambda cfg, mine=None: routers[next(order)])
    monkeypatch.setattr(R, "start_feeds", lambda cfg: {})
    monkeypatch.setattr(R, "start_cpu_sampler", lambda: None)
    monkeypatch.setattr(R, "feed_answer", lambda feeds, chain, method, params: {"result": f"feed:{chain}:{method}"})

    class Proc:
        pid = 1

        def poll(self):
            return None
    monkeypatch.setattr(R.Shards, "_spawn", lambda self, i: Proc())
    cfg = {"rpc": {"listen": f"127.0.0.1:{port}", "relay_workers": 2, "relay_pin": {"polygon": 0, "base": 1, "bsc": 2}, "research_max_rps": 0}}
    for i in (1, 2):      # 係（本番では別のプロセス。ここでは同じプロセスの別のスレッドで、同じ serve を係として動かす）
        monkeypatch.setenv("QD_RELAY_SHARD", f"{i}/2")
        monkeypatch.setenv("QD_RELAY_SHARD_PORT", str(port + i))
        threading.Thread(target=R.serve, args=(cfg,), daemon=True).start()
        assert wait_for(lambda: urllib.request.urlopen(f"http://127.0.0.1:{port + i}/ping", timeout=1).status == 200)
    monkeypatch.delenv("QD_RELAY_SHARD")
    monkeypatch.delenv("QD_RELAY_SHARD_PORT")
    threading.Thread(target=R.serve, args=(cfg,), daemon=True).start()
    assert wait_for(lambda: all(json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read())["shards"][k]["ready"] for k in ("1", "2")))

    assert post(port, "/live/polygon", {"id": 7, "method": "eth_call", "params": []}) == {"jsonrpc": "2.0", "result": "p:polygon:eth_call", "id": 7}
    r = post(port, "/live/base", {"id": 8, "method": "eth_call", "params": [1]}, {"X-QD-Caller": "liq_morpho_base", "X-QD-Fresh": "1"})
    assert r == {"jsonrpc": "2.0", "result": "w1:base:eth_call", "id": 8}
    assert routers["w1"].seen[-1] == ("live", "base", "eth_call", True)                       # 見出し（呼び出し元・Fresh）もそのまま届く
    assert ("liq_morpho_base", "live", "base") in routers["w1"].callers and not routers["p"].seen[1:]
    assert post(port, "/paper/bsc", {"id": 1, "method": "eth_blockNumber", "params": []})["result"] == "w2:bsc:eth_blockNumber"
    # pending の受け口の要求は、担当が係のチェーンでも入口のプロセスが答える
    assert post(port, "/live/base", {"id": 2, "method": "qd_pendingSince", "params": []})["result"] == "feed:base:qd_pendingSince"
    # まとめた要求（リスト）は、係に渡っても今までどおりの断り方
    assert post(port, "/paper/base", [{"id": 1, "method": "eth_chainId"}])["error"]["code"] == -32600
    st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).read())
    assert st["shards"]["1"]["forwarded"] >= 2 and st["shards"]["2"]["forwarded"] == 1 and st["shards"]["1"]["chains_pinned"] == ["base"]
    assert {p["name"] for p in st["providers"]} == {"p_w1", "p_w2"}                          # 入口の提供元は、入口の担当のチェーンの分だけ（ここでは無い）
    assert st["usage"]["live:p"] == len(routers["p"].seen) + len(routers["w1"].seen) + len(routers["w2"].seen)
    assert st["callers"]["liq_morpho_base:live:base"] == 1
    assert st["shards"]["1"]["fwd_live_n"] == 1 and st["shards"]["1"]["fwd_live_avg_ms"] is not None and st["shards"]["2"]["fwd_live_n"] == 0      # 本番の要求だけの渡す時間
    assert st["shards"]["1"]["fwd_avg_ms"] is not None and "rss_mb" in st and "rss_mb" in st["shards"]["1"]      # 渡す手間とメモリが係ごとに見える


def test_parent_answers_itself_when_a_shard_is_down():
    port = free_port(2)
    s = R.Shards(1, {"polygon": 0, "base": 1}, port, spawn=lambda i: None)
    assert s.forward("polygon", "/live/polygon", b"{}", {}) is None and not s.fallback      # 入口の担当：渡さない
    assert s.forward("base", "/live/base", b"{}", {}) is None and s.fallback[1] == 1         # 係がまだ起きていない：入口が自分で処理する
    s.ready[1] = True
    assert s.forward("base", "/live/base", b"{}", {}) is None and s.fallback[1] == 2         # 起きているはずが、つながらない：同じ


def test_dead_shard_is_started_again():
    now, made = [0.0], []

    class Proc:
        def __init__(self):
            self.dead = False

        def poll(self):
            return 1 if self.dead else None
    s = R.Shards(1, {}, free_port(2), spawn=lambda i: (made.append(Proc()), made[-1])[1], clock=lambda: now[0])
    s.ping = lambda i: True
    s.tick()
    assert len(made) == 1 and not s.ready.get(1)
    s.tick()
    assert s.ready[1]
    made[0].dead = True
    now[0] = 2.0
    s.tick()
    assert not s.ready[1] and len(made) == 1          # 5 秒は空ける（落ち続ける係を回し続けない）
    now[0] = 6.0
    s.tick()
    assert len(made) == 2 and s.restarts[1] == 1


def test_stats_are_added_up():
    own = {"usage": {"live:a": 2}, "join_miss": 1, "providers": [{"name": "a", "chains": ["polygon"]}, {"name": "b", "chains": ["base"]}],
           "live_send": {"polygon": {"ok": 1}, "base": {"ok": 0}}, "chains": ["polygon", "base"],
           "handler_ms": {"live": {"n": 2, "avg_ms": 10.0, "max_ms": 12.0, "over_2s": 0}}, "cpu_sample": {"samples": 5}, "pending_feeds": {"polygon": {}}}
    w = {"usage": {"live:a": 3, "unit:c": 1}, "join_miss": 2, "providers": [{"name": "b", "chains": ["base"], "calls": 9}],
         "live_send": {"base": {"ok": 4}}, "chains": ["base"], "handler_ms": {"live": {"n": 6, "avg_ms": 30.0, "max_ms": 99.0, "over_2s": 1}}, "cpu_sample": {"samples": 7}}
    out = R.merge_stats(own, {1: w}, lambda c: c == "polygon")
    assert out["usage"] == {"live:a": 5, "unit:c": 1} and out["join_miss"] == 3
    assert out["providers"] == [{"name": "a", "chains": ["polygon"]}, {"name": "b", "chains": ["base"], "calls": 9}]
    assert out["live_send"] == {"polygon": {"ok": 1}, "base": {"ok": 4}}
    assert out["handler_ms"]["live"] == {"n": 8, "avg_ms": 25.0, "max_ms": 99.0, "over_2s": 1}
    assert out["cpu_sample"] == {"samples": 5} and "pending_feeds" in out


def test_a_shard_builds_only_its_own_chains(monkeypatch):
    monkeypatch.setattr(R, "providers_from_chains", lambda ps: [R.Provider("pn_kava", ["kava"], "http://k", 3, 1, ["paper"])])
    monkeypatch.setattr(R, "providers_from_keys", lambda ps: [R.Provider("ankr_base", ["base"], "http://a", 3, 1, ["paper"]), R.Provider("ankr_bsc", ["bsc"], "http://b", 3, 1, ["paper"])])
    probed = []
    monkeypatch.setattr(R, "probe_keyed", lambda ps: (probed.extend(p.name for p in ps), ps)[1])
    monkeypatch.setattr(R, "providers_from_public", lambda ps: [R.Provider("pub_base_1", ["base"], "http://p", 3, 1, ["paper"]), R.Provider("pub_sei_1", ["sei"], "http://s", 3, 1, ["paper"])])
    cfg = {"rpc": {"providers": [{"name": "x_base", "chains": ["base"], "url": "http://x", "rps": 5, "monthly": 1, "lanes": ["live"]},
                                 {"name": "x_poly", "chains": ["polygon"], "url": "http://y", "rps": 5, "monthly": 1, "lanes": ["live"]}],
                   "reserve_for_live": 0.2, "research_reserve_block": 0.3, "cache_ttl_sec": 2}}
    r = R.build_router(cfg, mine=lambda c: c == "base")
    assert sorted(p.name for p in r.providers) == ["ankr_base", "pub_base_1", "x_base"] and probed == ["ankr_base"]      # ほかの係のチェーンは持たない・確かめにも行かない
    assert len(R.build_router(cfg).providers) == 7


def test_config_is_set_and_can_be_turned_off():
    import yaml
    rc = yaml.safe_load((R.Path(R.__file__).resolve().parents[2] / "config" / "agentdesk.yaml").read_text(encoding="utf-8"))["rpc"]
    assert rc["relay_workers"] == 4 and rc["relay_pin"]["polygon"] == 4 and all(0 <= v <= 4 for v in rc["relay_pin"].values())
    assert list(rc["relay_pin"].values()).count(4) == 1          # Polygon は係 4 に 1 つだけ固定（ほかに名前で散るチェーンは来る）
    src = (R.Path(R.__file__)).read_text(encoding="utf-8")
    assert 'os.environ.get("QD_RELAY_WORKERS"' in src


def test_memory_detail_and_arena_limit():
    """メモリの増え方の見分け（溜め込みか、返ったのに戻っていない分か）と、置き場の数の上限。"""
    assert R.mem_detail()["py_blocks"] > 1000
    out = R.merge_stats({"mem": {"py_blocks": 5}}, {1: {"mem": {"py_blocks": 7}}}, lambda c: True)
    assert out["mem"] == {"py_blocks": 5}                   # 足し合わせない（係ごとは shards.<番号>.mem）
    sh = (R.Path(R.__file__).resolve().parents[2] / "start_relay.sh").read_text(encoding="utf-8")
    assert sh.index("export MALLOC_ARENA_MAX") < sh.index("exec python")


def test_one_tls_context_for_all_connections(monkeypatch):
    """証明書の束は 1 回だけ読む（接続ごとに読み直すと、接続 1 本につき約 0.7 MB 増える）。確かめる中身は変えない。"""
    import ssl
    cls = next(v for v in vars(R).values() if isinstance(v, type) and hasattr(v, "post") and "pool" in (v.__init__.__code__.co_names))
    ctx = cls().pool.connection_pool_kw["ssl_context"]
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname and ctx.cert_store_stats()["x509_ca"] > 50
    monkeypatch.setenv("QD_RELAY_SHARED_TLS", "0")
    assert "ssl_context" not in cls().pool.connection_pool_kw
