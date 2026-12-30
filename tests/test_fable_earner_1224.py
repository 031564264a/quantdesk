"""12-24 オーナー指示：稼ぎ手（API）。鍵を稼ぎ手に渡さない受け渡し係と、main に出す前の確認係を確かめる。"""
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(rel, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def g(repo, *a):
    p = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false", *a], capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, (a, p.stderr)
    return p.stdout


def setup(tmp_path):
    origin, src, push = tmp_path / "origin.git", tmp_path / "src", tmp_path / "push"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(src)], check=True, capture_output=True)
    (src / "README.md").write_text("x\n")
    g(src, "checkout", "-q", "-B", "main")
    g(src, "add", "-A")
    g(src, "commit", "-qm", "init")
    g(src, "push", "-q", "origin", "HEAD:main")
    subprocess.run(["git", "clone", "-q", str(origin), str(push)], check=True, capture_output=True)
    for r in (src, push):
        g(r, "config", "core.autocrlf", "false")
    return origin, src, push


def commit(src, files, msg="c"):
    for rel, text in files.items():
        p = src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, newline="\n")
    g(src, "add", "-A")
    g(src, "commit", "-qm", msg)


def patches(src, tmp_path, n=[0]):
    n[0] += 1
    d = tmp_path / f"p{n[0]}"
    g(src, "format-patch", "-q", "-o", str(d), "origin/main..HEAD")
    return d


# 12-31：新しい単位には見込みの票が要る（tools/prospect.py）
TICKET = json.dumps({"kind": "research", "chain": "base", "copied_from": "なし（数えるだけ）", "decision": "watch", "why": "清算を数える",
                     "measured_at": time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600))})


def test_a_new_unit_needs_a_ticket_that_passes(tmp_path):
    """12-31：ほかの作り手と同じ関門。票の無い単位・通らない票の単位は main に出ない。もうある単位の直しには要らない。"""
    P = load("agents_fable/publish.py", "publish_t")
    for ticket, why in ((None, "が無い"), ("{", "オブジェクトではない"), (TICKET.replace("watch", "build"), "research の decision")):
        sub = tmp_path / str(len(why))
        sub.mkdir()
        origin, src, pub = setup(sub)
        commit(src, {"bots/fb_n/unit.py": "A = 1\n", **({"bots/fb_n/prospect.json": ticket} if ticket else {})})
        r = P.publish(pub, patches(src, sub))
        assert r["result"] == "rejected" and "fb_n" in r["reason"][0] and why in r["reason"][0], r


def test_a_contract_folder_added_to_an_old_unit_needs_a_ticket_too(tmp_path):
    """12-31 オーナー決定：票が通った単位だけを置く。前からある単位に契約（live/）を新しく付けるときも、live/ だけの新しいフォルダにも票が要る。
    もう live/ がある単位の中にファイルを足すだけなら要らない。"""
    P = load("agents_fable/publish.py", "publish_live")
    origin, src, pub = setup(tmp_path)
    commit(src, {"bots/fb_old/unit.py": "A = 1\n", "bots/fb_had/unit.py": "A = 1\n", "bots/fb_had/live/live.yaml": "chain: base\n"})
    g(src, "push", "-q", "origin", "HEAD:main")
    g(src, "fetch", "-q", "origin")
    for sub, files, bad in (("a", {"bots/fb_old/live/live.yaml": "chain: base\n"}, "fb_old"), ("b", {"bots/fb_only/live/live.yaml": "chain: base\n"}, "fb_only"),
                            ("c", {"bots/fb_had/live/Contract.sol": "// x\n", "bots/fb_had/unit.py": "A = 2\n"}, None)):
        g(src, "reset", "-q", "--hard", "origin/main")
        commit(src, files)
        (tmp_path / sub).mkdir()
        r = P.publish(pub, patches(src, tmp_path / sub))
        assert (r["result"] == "pushed") if bad is None else (r["result"] == "rejected" and bad in r["reason"][0] and "が無い" in r["reason"][0]), (sub, r)


def test_the_line_is_30_dollars_for_a_new_unit_and_1_dollar_for_an_old_one(tmp_path, monkeypatch):
    """12-31：新しい単位の線は月 30 ドル。前からある単位（agents/prospect_grandfathered.txt）に契約を付ける線は月 1 ドル。古い票・おかしい票では出さない。"""
    sys.path.insert(0, str(ROOT / "tests"))
    from test_prospect_gate_1230 import good
    P = load("agents_fable/publish.py", "publish_lines")
    day = lambda ago: time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600 - ago * 86400))  # noqa: E731
    put = lambda ago: json.dumps(good(chain="base", measured_at=day(ago), source={**good()["source"], "checked_at": day(ago)}, catchable_usd=6.0, catchable_max_day_usd=4.0, deploy_usd=0.0))  # noqa: E731
    old = "fb_liq_moonwell_op"                                   # 名簿にある、いまは止めている単位
    origin, src, pub = setup(tmp_path)
    commit(src, {f"bots/{old}/unit.py": "A = 1\n"})
    g(src, "push", "-q", "origin", "HEAD:main")
    g(src, "fetch", "-q", "origin")
    live, ticket = {f"bots/{old}/live/live.yaml": "chain: base\n"}, f"bots/{old}/prospect.json"
    for sub, files, why in (("a", {"bots/fb_n/unit.py": "A = 1\n", "bots/fb_n/prospect.json": put(0)}, "線 30 ドル"), ("b", {**live, ticket: put(15)}, "14 日より古い"),
                            ("c", {**live, ticket: put(0)}, None), ("d", {ticket: "{"}, "オブジェクトではない"), ("e", {ticket: put(15)}, None)):      # d・e：票だけを足すとき（書き方だけを見る）
        g(src, "reset", "-q", "--hard", "origin/main")
        commit(src, files)
        (tmp_path / sub).mkdir()
        g(pub, "fetch", "-q", "origin")
        r = P.publish(pub, patches(src, tmp_path / sub))
        assert (r["result"] == "pushed") if why is None else (r["result"] == "rejected" and why in r["reason"][0]), (sub, r)
        g(src, "fetch", "-q", "origin")
        if why is None and sub == "c":                          # 次の例のために、契約を付ける前の形に戻す
            g(src, "reset", "-q", "--hard", "origin/main")
            g(src, "rm", "-qr", f"bots/{old}/live", ticket)
            g(src, "commit", "-qm", "back")
            g(src, "push", "-q", "origin", "HEAD:main")
            g(src, "fetch", "-q", "origin")


def test_a_unit_that_showed_a_profit_may_get_its_contract_without_a_ticket(tmp_path, monkeypatch):
    """12-16 の決定 A・12-22「利益が出た時点で本番デプロイして」：動かす一覧の行に「# plus 日付」がある単位は、票が無くても契約を付けてよい。"""
    P = load("agents_fable/publish.py", "publish_plus")
    real = P.importlib.util.module_from_spec
    run = tmp_path / "only.txt"
    run.write_text("fb_old   # plus 2026-12-31 14:05 試算 +0.42 ドル\nfb_more\n", encoding="utf-8")

    def module(spec):
        m = real(spec)
        ex = spec.loader.exec_module
        monkeypatch.setattr(spec.loader, "exec_module", lambda x: (ex(x), setattr(x, "RUNNING", run))[0])
        return m
    monkeypatch.setattr(P.importlib.util, "module_from_spec", module)
    origin, src, pub = setup(tmp_path)
    commit(src, {"bots/fb_old/unit.py": "A = 1\n", "bots/fb_more/unit.py": "A = 1\n"})
    g(src, "push", "-q", "origin", "HEAD:main")
    g(src, "fetch", "-q", "origin")
    for unit, ok in (("fb_more", False), ("fb_old", True)):
        g(src, "reset", "-q", "--hard", "origin/main")
        commit(src, {f"bots/{unit}/live/live.yaml": "chain: base\n"})
        (tmp_path / unit).mkdir()
        r = P.publish(pub, patches(src, tmp_path / unit))
        assert r["result"] == ("pushed" if ok else "rejected"), (unit, r)


def test_the_gate_tests_are_not_rewritten_by_the_earner(tmp_path):
    """12-31：作る側が書き換えてよいテストは、単位のテスト（test_fb_*）だけ。票・関門・送る係のテストは出さない。"""
    m = load("agents_fable/publish.py", "fable_publish_gates")
    for f in (ROOT / "tests").glob("test_*.py"):
        assert bool(m.ALLOW.match(f"tests/{f.name}")) == f.name.startswith("test_fb_"), f.name
    origin, src, push = setup(tmp_path)
    commit(src, {"tests/test_ticket_gate_1231.py": "x = 1\n"})
    r = m.publish(push, patches(src, tmp_path))
    assert r["result"] == "rejected" and "触れない場所" in r["reason"][0], r


def test_good_commits_are_pushed_and_not_twice(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish1")
    origin, src, push = setup(tmp_path)
    commit(src, {"bots/fb_x_base/unit.py": "A = 1\n", "bots/fb_x_base/prospect.json": TICKET, "notes/fb/x.md": "# x\n", "tests/test_fb_x_base.py": "def test_a():\n    pass\n", "requests/rpc/q1.json": "{}\n"})
    r = m.publish(push, patches(src, tmp_path))
    assert r["result"] == "pushed" and r["commits"] == 1
    assert "bots/fb_x_base/unit.py" in g(origin, "ls-tree", "-r", "--name-only", "main")
    # 稼ぎ手の clone はまだ古い origin/main を見ている：同じパッチをもう一度渡しても、2 度は出さない
    r = m.publish(push, patches(src, tmp_path))
    assert r["result"] == "nothing" and r["already"] == 1
    assert g(origin, "rev-list", "--count", "main").strip() == "2"


def test_other_places_are_not_pushed(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish2")
    for rel in ("live/limits.yaml", "deploy/qd-sync.sh", ".claude/hooks/guard.py", "CLAUDE.md", "live/ai_reviewed.json", "runner/runner.py", "bots/ds_x/unit.py", "agents_fable/publish.py"):
        origin, src, push = setup(tmp_path / rel.replace("/", "_"))
        commit(src, {"bots/fb_ok/unit.py": "A = 1\n", "bots/fb_ok/prospect.json": TICKET})
        commit(src, {rel: "x\n"})
        r = m.publish(push, patches(src, tmp_path))
        assert r["result"] == "rejected" and rel in r["reason"][0], (rel, r)
        assert g(origin, "rev-list", "--count", "main").strip() == "1"      # 良いコミットも一緒に止まる
        assert g(push, "status", "--porcelain").strip() == "" and g(push, "rev-parse", "HEAD") == g(push, "rev-parse", "origin/main")


def test_key_words_and_live_lane_are_not_pushed(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish3")
    for i, line in enumerate(('PRIVATE_KEY = "0x"', 'RPC = "http://127.0.0.1:8545/live/base"', "mnemonic = 1")):
        origin, src, push = setup(tmp_path / str(i))
        commit(src, {"bots/fb_bad/unit.py": line + "\n", "bots/fb_bad/prospect.json": TICKET})
        r = m.publish(push, patches(src, tmp_path))
        assert r["result"] == "rejected", r
        assert g(origin, "rev-list", "--count", "main").strip() == "1"


def test_symlink_is_not_pushed(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish4")
    origin, src, push = setup(tmp_path)
    blob = subprocess.run(["git", "-C", str(src), "hash-object", "-w", "--stdin"], input="/etc/quantdesk/KILL", capture_output=True, text=True).stdout.strip()
    g(src, "update-index", "--add", "--cacheinfo", f"120000,{blob},notes/fb/link")
    g(src, "commit", "-qm", "link")
    r = m.publish(push, patches(src, tmp_path))
    assert r["result"] == "rejected" and "リンク" in r["reason"][0]


def test_log_text_has_no_credentials(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish5")
    assert "tok" not in m.scrub("To https://user:tok@github.com/a/b.git rejected") and "github.com/a/b.git" in m.scrub("To https://x:tok@github.com/a/b.git")


def test_key_proxy_swaps_the_token_for_the_key(tmp_path):
    seen = {}

    class Up(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen["key"], seen["path"] = self.headers.get("x-api-key"), self.path
            seen["body"] = self.rfile.read(int(self.headers.get("content-length") or 0))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for i in range(3):
                self.wfile.write(f"data: {i}\n\n".encode())
                self.wfile.flush()

    up = ThreadingHTTPServer(("127.0.0.1", 0), Up)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    env = {**os.environ, "QD_UP_URL": f"http://127.0.0.1:{up.server_address[1]}", "QD_UP_KEY": "real-key", "QD_TOKEN": "tok-1"}
    p = subprocess.Popen([sys.executable, str(ROOT / "agents_fable/key_proxy.py")], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        port = int(p.stdout.readline())
        url = f"http://127.0.0.1:{port}"

        def post(path, key):
            req = urllib.request.Request(url + path, data=b'{"a":1}', headers={"x-api-key": key, "content-type": "application/json"})
            return urllib.request.urlopen(req, timeout=10).read()

        assert post("/v1/messages", "tok-1") == b"data: 0\n\ndata: 1\n\ndata: 2\n\n"
        assert seen == {"key": "real-key", "path": "/v1/messages", "body": b'{"a":1}'}
        for path, key in (("/v1/messages", "wrong"), ("/v1/messages", "real-key"), ("/other", "tok-1")):
            seen.clear()
            try:
                post(path, key)
                raise AssertionError("通ってはいけない")
            except urllib.error.HTTPError as e:
                assert e.code == 401 and not seen
    finally:
        p.kill()
        up.shutdown()
    out = p.stdout.read() + p.stderr.read()
    assert "real-key" not in out


def test_runner_script_keeps_the_key_away_from_the_agent():
    s = (ROOT / "agents_fable/run_earner.sh").read_text(encoding="utf-8")
    assert "dangerously" not in s and "sudo -n -u qdbot" in s
    assert "ANTHROPIC_API_KEY=$T " in s and "ANTHROPIC_API_KEY=$K" not in s and "echo $K" not in s and 'echo "$K"' not in s
    assert s.index("unset K\nfor i") < s.index('"$CL" -p')      # 稼ぎ手を起こす前に、鍵の変数を消している
    assert "/etc/quantdesk/FABLE_EARNER_OFF" in s and "api_exhausted" in s
    sync = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")
    assert "qd-fable-earner" in sync and "fable_earner.tail.jsonl" in sync
    assert (ROOT / "deploy/qd-fable-earner.timer").exists() and "run_earner.sh" in (ROOT / "deploy/qd-fable-earner.service").read_text()
    prompt = (ROOT / "agents_fable/earner_prompt.md").read_text(encoding="utf-8")
    assert "push はできない" in prompt and "live/limits.yaml" in prompt and "earner-fable-api" in prompt


def test_cost_is_read_from_the_whole_output(tmp_path):
    """12-24 P193：費用が末尾 1,500 字より前にあっても記録に残る。"""
    s = (ROOT / "agents_fable/run_earner.sh").read_text(encoding="utf-8")
    line = next(x for x in s.splitlines() if x.startswith("COST="))
    (tmp_path / "res.json").write_text('{"type":"result","num_turns":81,"total_cost_usd":12.345,"result":"' + "x" * 5000 + '","uuid":"u"}', newline="\n")
    bash = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else "bash"
    p = subprocess.run([bash, "-c", f'RES=res.json; {line}\necho "$COST"; ls'], cwd=tmp_path, capture_output=True, text=True)
    assert '"total_cost_usd":12.345' in p.stdout and '"num_turns":81' in p.stdout and "res.json" not in p.stdout, p.stderr


def test_claims_can_be_published(tmp_path):
    m = load("agents_fable/publish.py", "pub_claims")
    assert m.ALLOW.match("notes/claims/fb_liq_x--earner-fable-api.txt") and m.ALLOW.match("notes/claims/hits--scout-fable-api.txt")


def conflict(tmp_path):
    """notes/axes.md を、ほかの役と稼ぎ手が同じ行で変えた状態（12-24 09:37 と同じ）。"""
    origin, src, push = setup(tmp_path)
    commit(src, {"notes/axes.md": "a\n", "bots/fb_a/unit.py": "A = 1\n", "bots/fb_a/prospect.json": TICKET})
    g(src, "push", "-q", "origin", "HEAD:main")
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(origin), str(other)], check=True, capture_output=True)
    g(other, "config", "core.autocrlf", "false")
    return origin, src, push, other


def test_one_conflict_does_not_stop_the_others(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish6")
    origin, src, push, other = conflict(tmp_path)
    commit(other, {"notes/axes.md": "other\n"})
    g(other, "push", "-q", "origin", "HEAD:main")
    commit(src, {"notes/axes.md": "mine\n"}, "軸の表を直す")
    commit(src, {"bots/fb_b/unit.py": "B = 1\n", "bots/fb_b/prospect.json": TICKET})
    r = m.publish(push, patches(src, tmp_path))
    assert r["result"] == "pushed" and r["commits"] == 1, r
    assert [(x["subject"], x["why"]) for x in r["left"]] == [("軸の表を直す", "conflict")]
    assert g(origin, "show", "main:notes/axes.md") == "other\n" and g(origin, "show", "main:bots/fb_b/unit.py") == "B = 1\n"
    r = m.publish(push, patches(src, tmp_path))      # 次の回：出た分は 2 度出さず、残りは残ったまま
    assert r["result"] == "apply_failed" and len(r["left"]) == 1, r
    assert g(push, "status", "--porcelain").strip() == ""


def test_code_that_depends_on_a_held_commit_is_held_too(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish7")
    origin, src, push, other = conflict(tmp_path)
    commit(other, {"bots/fb_a/unit.py": "A = 9\n"})
    g(other, "push", "-q", "origin", "HEAD:main")
    commit(src, {"bots/fb_a/unit.py": "A = 2\n"})
    commit(src, {"bots/fb_a/extra.py": "X = 1\n"})
    commit(src, {"tests/test_fb_a.py": "UNIT = 'bots/fb_a/unit.py'\n"})
    commit(src, {"notes/ok.md": "ok\n"})
    r = m.publish(push, patches(src, tmp_path))
    assert r["result"] == "pushed" and r["commits"] == 1 and [x["why"] for x in r["left"]] == ["conflict", "depends", "depends"], r
    names = g(origin, "ls-tree", "-r", "--name-only", "main")
    assert "notes/ok.md" in names and "extra.py" not in names and "test_fb_a" not in names


def test_push_race_is_retried_at_once(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish8")
    origin, src, push, other = conflict(tmp_path)
    commit(src, {"notes/mine.md": "m\n"})
    real, n = m.git, [0]

    def racing(repo, *a, **kw):
        if a[0] == "push" and not n[0]:      # 出す直前に、ほかの役が先に push する
            n[0] = 1
            commit(other, {"notes/race.md": "r\n"})
            g(other, "push", "-q", "origin", "HEAD:main")
        return real(repo, *a, **kw)

    m.git = racing
    r = m.publish(push, patches(src, tmp_path))
    assert r["result"] == "pushed" and n[0] == 1, r
    assert {"notes/mine.md", "notes/race.md"} <= set(g(origin, "ls-tree", "-r", "--name-only", "main").split())


def test_runner_keeps_what_was_not_published(tmp_path):
    s = (ROOT / "agents_fable/run_earner.sh").read_text(encoding="utf-8")
    assert s.index("&& publish keep") < s.index("reset -q --hard origin/main") < s.index('"$CL" -p') < s.rindex("publish keep")
    assert "/var/lib/qd-earner/held/" in (ROOT / "agents_fable/earner_prompt.md").read_text(encoding="utf-8")


def test_handover_to_the_pc_earner():
    """12-24 オーナー指示「情報を全てこっちに連携」「pc の方の稼ぎ手に引き継いで」：回の終わりに、main に出ていないものを wiki へ出し、PC の稼ぎ手が続ける。"""
    s = (ROOT / "agents_fable/run_earner.sh").read_text(encoding="utf-8")
    assert s.rindex("publish keep") < s.index("REPORT=$(") < s.index('rm -f "$RES"') < s.rindex('handover "$ST" "$REPORT"')
    assert "$HO/work.patch" in s and "$HO/held.mbox" in s and "$HO/summary.md" in s
    assert "'bots/fb_*' notes requests/rpc tests" in s      # 出してよい場所だけ
    assert s.count("ST=api_exhausted;") == 1 and s.count("ST=done;") == 1 and s.count("ST=failed;") == 1
    sync = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")
    assert "wiki/status/fable_earner_handover" in sync
    assert "agents_fable/handover/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    doc = (ROOT / ".claude/agents/earner.md").read_text(encoding="utf-8")
    assert "API の稼ぎ手から引き継ぐ" in doc and "status/fable_earner_handover/summary.md" in doc and "held.mbox" in doc and "work.patch" in doc
    assert "handover-earner-fable-api.md" in (ROOT / "agents_fable/earner_prompt.md").read_text(encoding="utf-8")


def test_pause_flag_switches_at_the_end_of_a_run():
    """12-24 オーナー指示「キリのいいところで切り替え」：印がある間は新しい回を始めず、残りを出して引き継ぎを書き、paused を 1 回だけ記録する。"""
    s = (ROOT / "agents_fable/run_earner.sh").read_text(encoding="utf-8")
    assert s.index("flock -n 9") < s.index('[ -f agents_fable/EARNER_PAUSE ] && [ "$LS" = paused ] && exit 0')
    i = s.index("if [ -f agents_fable/EARNER_PAUSE ]; then")
    block = s[i:s.index("\nfi\n", i)]
    assert "unset K" in block and "publish keep; handover done" in block and "note paused" in block and "exit 0" in block
    assert s.index("handover() {") < i < s.index("&& publish keep") < s.index("QD_UP_KEY=")      # 鍵の受け渡し係も稼ぎ手も起こさない
