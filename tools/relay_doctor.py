#!/usr/bin/env python3
"""RPC 中継の定期の点検と対策（qd-sync が 15 分ごとに実行）。12-22 オーナー「RPC が頻繁に詰まってるので定期的に対策するようにして」。

秒単位の対策（断られたら速さを半分・外す時間を倍々・失敗の多い提供元は後回し）は中継（quantdesk/agentdesk/rpc_relay.py）が自分でする。
ここでは前回からの増分で、(1) どのレーン・チェーンが詰まったかを記録し、(2) 失敗し続ける公開ノードを 24 時間外す一覧
（config/rpc_bad.json）に載せ、(3) 要るときだけ公開ノードの作り直しを頼む（config/rpc_rebuild。qd-sync が読んで作り直し、中継を再起動）。
作り直しは、本番の列（live）が詰まり続けた時だけ 6 時間に 1 回まで、ほかは 24 時間に 1 回まで（P233：paper・research はいつも詰まっていて、作り直しても遅れは減らなかった）。鍵付きの提供元・本番の設定（limits.yaml）には触らない。

使い方: relay_doctor.py [リポジトリ]　出力: wiki/status/relay_health.json（今回・問題・対策・直近 2 日の履歴）
"""
import json
import re
import sys
import time
from pathlib import Path

MIN_CALLS = 100          # これより少ない呼び出しでは詰まりと言わない
WAIT_RATE = 0.20         # 呼び出しに対する「待ち」の割合
DENIED = 10              # 断り（どこにも送れなかった）の回数
NODE_MIN, NODE_FAIL, NODE_STRIKES = 20, 0.30, 3   # 公開ノード：20 回以上で失敗 3 割以上が 3 回続けば外す
CLOG_STREAK = 3
UNIT_SLOW = 0.10         # 12-24 meta（P207）：本番に出た単位の列（unit）で、0.5 秒を超えた呼び出しがこの割合以上なら「遅い」
BAD_SEC, REBUILD_SEC, REBUILD_IDLE_SEC = 86400, 6 * 3600, 24 * 3600   # 12-25 meta（P233）：6 時間ごとは本番の列（live）が詰まり続けた時だけ。ほかは 24 時間
HISTORY = 192
KEY_DEAD = re.compile(r"api key (?:is |has been |was )?(?:disabled|deactivated|suspended|revoked|expired)", re.I)   # 12-23 meta（P176）：直せるのはオーナーだけなので、名前を出す
QUOTA_OUT = re.compile(r"monthly (?:free )?(?:request |usage |credit )?(?:limit|quota)|payment required", re.I)   # 12-23 meta（P177）：無料枠の使い切り・支払い待ち。点検には何も出ていなかった
FAIL_KINDS = ("timeout", "server_error", "rate_limited", "bad_response")


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def by_method(st):
    """「レーン:チェーン:メソッド」ごとの、待った呼び出しの理由の数（提供元の名前は落とす）。中継の wait_why から。research は中継が数えていない。"""
    out = {}
    for k, v in (st.get("wait_why") or {}).items():
        for r, n in v.items():
            kk = f"{k}|{r.rsplit('=', 1)[-1]}"
            out[kk] = out.get(kk, 0) + n
    return out


def why_of(d_why, lc):
    """詰まった所で、どのメソッドが・提供元のどの理由で待っていたか（多い順に 1 つのメソッドと 3 つの理由、割合）。
    12-23 meta（P167）：待ちの数だけでは、急ぎの読みの詰まりか、古いログの読み（old が多い eth_getLogs）が 1 つの提供元に並んでいるだけかが分からなかった。"""
    ms, rs = {}, {}
    for k, n in d_why.items():
        head, r = k.rsplit("|", 1)
        if n > 0 and head.rsplit(":", 1)[0] == lc:
            m = head.rsplit(":", 1)[1]
            ms[m] = ms.get(m, 0) + n
            rs.setdefault(m, {})[r] = n
    if not ms:
        return None
    m = max(ms, key=ms.get)
    return {"method": m, "share": round(ms[m] / sum(ms.values()), 2),
            "reasons": {r: round(n / ms[m], 2) for r, n in sorted(rs[m].items(), key=lambda x: -x[1])[:3]}}


def delay_of(d_ms, lc):
    """その所の呼び出し 1 回の平均ミリ秒と、0.5 秒・2 秒を超えた割合。中継がまだ数えていなければ None。
    12-24 meta（P179）：wait_rate は 0.2 秒寝た回数の比で、bot が実際にどれだけ待たされたかではない。"""
    n = d_ms.get(f"{lc}|n", 0)
    if n <= 0:
        return None
    return {"avg_ms": round(d_ms.get(f"{lc}|sum", 0) / n, 1), "over_500ms": round(d_ms.get(f"{lc}|over_500ms", 0) / n, 4),
            "over_2s": round(d_ms.get(f"{lc}|over_2s", 0) / n, 4)}


def snapshot(st):
    calls = {}
    for k, v in (st.get("callers") or {}).items():
        lc = ":".join(k.rsplit(":", 2)[1:])
        calls[lc] = calls.get(lc, 0) + v
    return {"calls": calls, "waits": st.get("rps_wait_by") or {}, "denied": st.get("denied_by") or {}, "why": by_method(st),
            "slow": {k: v.get("over_2s", 0) for k, v in (st.get("handler_ms") or {}).items()},
            "n": {k: v.get("n", 0) for k, v in (st.get("handler_ms") or {}).items()},
            "ms": {f"{k}|{x}": v.get(x, 0) for k, v in (st.get("handler_by") or {}).items() for x in ("n", "sum", "over_500ms", "over_2s")},
            "nodes": {p["name"]: [p.get("calls") or 0, sum((p.get("errors") or {}).get(k, 0) for k in FAIL_KINDS)]
                      for p in st.get("providers") or []}}


def diff(cur, prev):
    """前回からの増分。中継が再起動して数字が戻っていれば、今の値をそのまま使う。"""
    # 12-22 meta P133：合計だけで見ると、再起動の後すぐに前より多く呼ばれた回を見逃し、待ちが −18,610 と出た。どれか 1 つでも減っていれば再起動
    if not prev or any(cur[k].get(x, 0) < v for k in ("n", "calls", "waits", "denied") for x, v in (prev.get(k) or {}).items()):
        prev = {}
    out = {k: {x: v - (prev.get(k) or {}).get(x, 0) for x, v in cur.get(k, {}).items()} for k in ("calls", "waits", "denied", "slow", "n", "why", "ms")}
    out["nodes"] = {x: [v[i] - (prev.get("nodes") or {}).get(x, [0, 0])[i] for i in (0, 1)] for x, v in cur["nodes"].items()}
    return out


def unit_delays(d_ms, streak):
    """本番に出た単位の列（unit）の（チェーンごとの所要, 遅い所, 続いた回数）。呼び出し元の数は paper の名前で数えられていて clogged に出ないので、所要だけで見る。"""
    ms = {k.split(":")[1].split("|")[0]: delay_of(d_ms, k.split("|")[0]) for k, n in d_ms.items()
          if k.startswith("unit:") and k.endswith("|n") and n >= MIN_CALLS}
    slow = {c: x["over_500ms"] for c, x in sorted(ms.items(), key=lambda i: -i[1]["over_500ms"]) if x["over_500ms"] >= UNIT_SLOW}
    return ms, slow, {c: (streak or {}).get(c, 0) + 1 for c in slow}


def examine(st, public, state, now):
    """(報告, 次回の状態, 外す一覧, 作り直すか)"""
    cur = snapshot(st)
    d = diff(cur, state.get("snap"))
    clogged, streaks = [], {}
    for lc, n in d["calls"].items():
        w, x = d["waits"].get(lc, 0), d["denied"].get(lc, 0)
        if (n >= MIN_CALLS and w / n > WAIT_RATE) or x >= DENIED:
            streaks[lc] = (state.get("clog") or {}).get(lc, 0) + 1
            clogged.append({"lane": lc.split(":")[0], "chain": lc.split(":")[1], "calls": n, "waits": w, "denied": x,
                            "wait_rate": round(w / n, 3) if n else None, "in_a_row": streaks[lc], "why": why_of(d["why"], lc), "delay": delay_of(d["ms"], lc)})
    clogged.sort(key=lambda c: (c["lane"] != "live", -c["waits"]))
    url = {f"pub_{c['name']}_{i}": e["url"] for c in public for i, e in enumerate(c.get("endpoints") or [])}
    bad = {u: t for u, t in (state.get("bad") or {}).items() if t > now}
    strikes, new_bad = {}, []
    for name, (n, f) in d["nodes"].items():
        if name not in url or n < 1:
            if name in url and (state.get("strikes") or {}).get(name):
                strikes[name] = state["strikes"][name]     # 使われなかった回は数えも忘れもしない
            continue
        if n >= NODE_MIN and f / n >= NODE_FAIL or n < NODE_MIN and f == n and f >= 3:
            strikes[name] = (state.get("strikes") or {}).get(name, 0) + 1
            if strikes[name] >= NODE_STRIKES and url[name] not in bad:
                bad[url[name]] = now + BAD_SEC
                new_bad.append(name)
    long_clog = [c for c in clogged if c["in_a_row"] >= CLOG_STREAK]
    pending = bool(new_bad or long_clog or state.get("want"))
    live_clog = any(c["lane"] == "live" for c in long_clog)
    rebuild = pending and now - state.get("rebuilt", 0) >= (REBUILD_SEC if live_clog else REBUILD_IDLE_SEC)
    n_all = sum(d["n"].values())
    unit_ms, unit_slow, unit_row = unit_delays(d["ms"], state.get("unit_slow"))
    row = {"t": round(now), "calls": n_all, "waits": sum(d["waits"].values()), "denied": sum(d["denied"].values()),
           "over_2s": sum(d["slow"].values()), "clogged": [f"{c['lane']}:{c['chain']}" for c in clogged],
           "live_ms": {lc.split(":")[1]: x for lc in d["calls"] if lc.startswith("live:") and (x := delay_of(d["ms"], lc))},
           "unit_slow": unit_slow}
    actions = [f"公開ノード {n} を 24 時間外す（失敗が続いた）" for n in new_bad]
    if unit_slow:
        actions.append("本番に出た単位の列が遅い：" + "・".join(f"{c} {v:.0%}（{unit_row[c]} 回続けて）" for c, v in unit_slow.items()))
    if rebuild:
        actions.append("公開ノードの一覧を作り直して中継を再起動")
    # 12-31：月の枠切れを混雑と同じ番号で返す所がある（chainstack_base。12-27 から 12-31 まで名前が出なかった）ので、混雑に数えた文も見る
    plan = {p["name"]: " / ".join(str(((p.get("last_err") or {}).get(k) or {}).get("message", "")) for k in ("plan_limited", "rate_limited"))
            for p in st.get("providers") or [] if (p.get("cooldown_sec") or 0) > 0}
    dead = sorted(k for k, m in plan.items() if KEY_DEAD.search(m))
    out = sorted(k for k, m in plan.items() if QUOTA_OUT.search(m) and k not in dead)
    if dead:
        actions.append(f"鍵が止められている提供元 {len(dead)}（オーナーの確認が要る）")
    fast = [p["name"] for p in st.get("providers") or [] if p.get("daily") and p["name"] in out]
    if fast:
        actions.append(f"送る直前の確かめに使う、いちばん速い口（{'・'.join(fast)}）の月の無料枠が切れている")
    if out:
        actions.append(f"無料枠の使い切り・支払い待ちの提供元 {len(out)}（{'・'.join(sorted({k.split('_')[0] for k in out}))}）")
    hist = ((state.get("history") or []) + [row])[-HISTORY:]
    rep = {"updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)), "ok": not clogged, **row,
           "clogged": clogged[:12], "unit_ms": unit_ms, "actions": actions, "key_dead": dead, "quota_out": out, "excluded_nodes": len(bad),
           "slowed": sorted((p["name"] for p in st.get("providers") or [] if p.get("rps_now", 0) < p.get("rps", 0)))[:40],
           "history": hist}
    new = {"snap": cur, "clog": streaks, "unit_slow": unit_row, "strikes": {} if rebuild else strikes, "bad": bad, "history": hist,
           "want": pending and not rebuild, "rebuilt": now if rebuild else state.get("rebuilt", 0)}
    return rep, new, bad, rebuild


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/ubuntu/quantdesk")
    st = load(root / "wiki/status/relay_stats.json", {})
    if not st.get("providers"):
        print("relay_stats.json が読めない（中継の再起動中など）。今回は何もしない")
        return
    sp = root / "config/rpc_doctor_state.json"
    rep, state, bad, rebuild = examine(st, load(root / "config/public_rpcs.json", []), load(sp, {}), time.time())
    (root / "config/rpc_bad.json").write_text(json.dumps(bad, indent=1), encoding="utf-8")
    sp.write_text(json.dumps(state), encoding="utf-8")
    (root / "wiki/status/relay_health.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    if rebuild:
        (root / "config/rpc_rebuild").touch()
    print(rep["updated"], "clogged", len(rep["clogged"]), "actions", rep["actions"])


if __name__ == "__main__":
    main()
