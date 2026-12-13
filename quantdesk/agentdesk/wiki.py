"""エージェント間の唯一の知見共有先。
- 1書き込み = 1 git コミット（作者 = 役割/モデル）
- 類似ページがあれば新規作成をコードで拒否（エージェントの自主性に任せない）
- 検索は上位 k 件で打ち切り、閲覧は全件ログに残す
- 検索の改修は評価セットの前後比較で判断する"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class DuplicatePage(Exception):
    def __init__(self, page_id: str, score: float):
        super().__init__(f"similar page exists: {page_id} (similarity {score:.2f}); update it with --update {page_id}")
        self.page_id, self.score = page_id, score


@dataclass
class Page:
    pid: str
    title: str
    type: str
    author: str
    created: str
    updated: str
    tags: list
    body: str

    def text(self) -> str:
        return f"{self.title}\n{' '.join(self.tags)}\n{self.body}"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(title: str) -> str:
    s = re.sub(r"[^0-9A-Za-z]+", "-", title).strip("-").lower()[:40]
    h = hashlib.sha1(title.encode()).hexdigest()[:6]
    return f"{s}-{h}" if s else h


class Wiki:
    def __init__(self, root: str | Path = "wiki", k: int = 10, dup_threshold: float = 0.75,
                 page_types: list[str] | None = None, use_git: bool = True):
        self.root = Path(root)
        self.pages_dir = self.root / "pages"
        self.pages_dir.mkdir(parents=True, exist_ok=True)
        self.reads = self.root / "_reads.jsonl"
        self.k, self.dup = k, dup_threshold
        self.types = page_types
        self.use_git = use_git
        if use_git and not (self.root / ".git").exists():
            self._git("init", "-q")
            self._git("config", "user.email", "agents@quantdesk.local")
            self._git("config", "user.name", "agentdesk")

    # ---------- storage
    def _git(self, *args, author: str | None = None):
        if not self.use_git:
            return
        env = None
        if author:
            import os
            env = {**os.environ, "GIT_AUTHOR_NAME": author, "GIT_COMMITTER_NAME": author}
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, env=env)

    def _path(self, pid: str) -> Path:
        return self.pages_dir / f"{pid}.md"

    def load(self, pid: str) -> Page:
        raw = self._path(pid).read_text(encoding="utf-8")
        _, fm, body = raw.split("---\n", 2)
        m = yaml.safe_load(fm)
        return Page(pid, m["title"], m["type"], m["author"], m["created"], m["updated"], m.get("tags", []), body.strip())

    def all(self) -> list[Page]:
        return [self.load(p.stem) for p in sorted(self.pages_dir.glob("*.md"))]

    def _save(self, page: Page, msg: str):
        fm = yaml.safe_dump({"title": page.title, "type": page.type, "author": page.author, "created": page.created,
                             "updated": page.updated, "tags": page.tags}, allow_unicode=True, sort_keys=False)
        self._path(page.pid).write_text(f"---\n{fm}---\n{page.body}\n", encoding="utf-8")
        self._git("add", str(self._path(page.pid).relative_to(self.root)))
        self._git("commit", "-q", "-m", msg, author=page.author)

    # ---------- write
    def write(self, title: str, body: str, type: str, author: str, tags: list | None = None,
              update: str | None = None) -> str:
        if self.types and type not in self.types:
            raise ValueError(f"type must be one of {self.types}")
        if "/" not in author:
            raise ValueError("author must be '<role>/<model>'")
        tags = tags or []
        if update:
            p = self.load(update)
            p.body = p.body + f"\n\n## {_now()} — {author}\n{body.strip()}"
            p.updated = _now()
            p.tags = sorted(set(p.tags) | set(tags))
            self._save(p, f"update {update}: {title}")
            return update
        hit = self._most_similar(f"{title}\n{' '.join(tags)}\n{body}")
        if hit and hit[1] >= self.dup:
            raise DuplicatePage(*hit)
        pid = _slug(title)
        if self._path(pid).exists():
            raise DuplicatePage(pid, 1.0)
        now = _now()
        self._save(Page(pid, title, type, author, now, now, tags, body.strip()), f"new {type}: {title}")
        return pid

    # ---------- search
    def _matrix(self, pages):
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3), sublinear_tf=True)
        X = vec.fit_transform([p.text() for p in pages])
        return vec, X

    def _most_similar(self, text: str):
        pages = self.all()
        if not pages:
            return None
        vec, X = self._matrix(pages)
        s = cosine_similarity(vec.transform([text]), X)[0]
        i = int(s.argmax())
        return pages[i].pid, float(s[i])

    def search(self, query: str, k: int | None = None, session: str = "", min_score: float = 0.05):
        pages = self.all()
        if not pages:
            return []
        vec, X = self._matrix(pages)
        s = cosine_similarity(vec.transform([query]), X)[0]
        order = s.argsort()[::-1][: (k or self.k)]
        out = [(pages[i].pid, pages[i].title, round(float(s[i]), 3)) for i in order if s[i] >= min_score]
        self._log_read(session, "search", query, [o[0] for o in out])
        return out

    def recent(self, n: int = 20, session: str = ""):
        pages = sorted(self.all(), key=lambda p: p.updated, reverse=True)[:n]
        self._log_read(session, "recent", "", [p.pid for p in pages])
        return [(p.pid, p.title, p.updated, p.author) for p in pages]

    def open(self, pid: str, session: str = "") -> Page:
        self._log_read(session, "open", "", [pid])
        return self.load(pid)

    def _log_read(self, session, action, query, pids):
        with self.reads.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": _now(), "session": session, "action": action, "q": query, "pages": pids},
                               ensure_ascii=False) + "\n")

    # ---------- evaluation
    def evaluate(self, evalset: list[dict], k: int | None = None) -> dict:
        """evalset: [{"q": 問い, "expect": page_id}] → recall@k, 0件率, 平均ヒット数"""
        k = k or self.k
        hits, zero, counts = 0, 0, []
        for item in evalset:
            res = self.search(item["q"], k=k, session="_eval")
            ids = [r[0] for r in res]
            hits += item["expect"] in ids
            zero += len(ids) == 0
            counts.append(len(ids))
        n = max(1, len(evalset))
        return {"n": len(evalset), f"recall@{k}": hits / n, "zero_hit_rate": zero / n,
                "mean_hits": sum(counts) / n}

    def stats(self) -> dict:
        pages = self.all()
        reads = []
        if self.reads.exists():
            reads = [json.loads(l) for l in self.reads.read_text(encoding="utf-8").splitlines() if l.strip()]
        opened = {}
        for r in reads:
            if r["action"] == "open":
                for p in r["pages"]:
                    opened[p] = opened.get(p, 0) + 1
        never = sum(1 for p in pages if p.pid not in opened)
        return {"pages": len(pages), "reads": len(reads), "never_opened": never,
                "by_type": {t: sum(1 for p in pages if p.type == t) for t in {p.type for p in pages}}}
