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


def test_good_commits_are_pushed_and_not_twice(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish1")
    origin, src, push = setup(tmp_path)
    commit(src, {"bots/fb_x_base/unit.py": "A = 1\n", "notes/fb/x.md": "# x\n", "tests/test_fb_x_base.py": "def test_a():\n    pass\n", "requests/rpc/q1.json": "{}\n"})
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
        commit(src, {"bots/fb_ok/unit.py": "A = 1\n"})
        commit(src, {rel: "x\n"})
        r = m.publish(push, patches(src, tmp_path))
        assert r["result"] == "rejected" and rel in r["reason"][0], (rel, r)
        assert g(origin, "rev-list", "--count", "main").strip() == "1"      # 良いコミットも一緒に止まる
        assert g(push, "status", "--porcelain").strip() == "" and g(push, "rev-parse", "HEAD") == g(push, "rev-parse", "origin/main")


def test_key_words_and_live_lane_are_not_pushed(tmp_path):
    m = load("agents_fable/publish.py", "fable_publish3")
    for i, line in enumerate(('PRIVATE_KEY = "0x"', 'RPC = "http://127.0.0.1:8545/live/base"', "mnemonic = 1")):
        origin, src, push = setup(tmp_path / str(i))
        commit(src, {"bots/fb_bad/unit.py": line + "\n"})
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
