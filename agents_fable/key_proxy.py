#!/usr/bin/env python3
"""稼ぎ手（API）の鍵の受け渡し係（12-24 オーナー指示「API で稼ぎ手と全く同じ作業をさせて」）。

稼ぎ手（Claude Code）は権限の無い利用者 qdbot で動き、道具（Bash）を自由に使う。API の鍵をそのまま渡すと、稼ぎ手が鍵の値を読めてしまう。
この係（ubuntu で動く）が 127.0.0.1 で待ち、稼ぎ手からの問い合わせに本物の鍵を付けて Anthropic へ渡す。稼ぎ手に渡すのは、この回だけの合言葉（QD_TOKEN）。
- 受けるのは /v1/ で始まる道だけ。合言葉が違えば 401。
- 鍵の値は表示しない・ファイルに書かない・答えに混ぜない。
使い方：QD_UP_KEY=<鍵> QD_TOKEN=<合言葉> python key_proxy.py → 1 行目に待っている番号（port）を出す。
"""
import http.client
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UP = urllib.parse.urlsplit(os.environ.get("QD_UP_URL", "https://api.anthropic.com"))
KEY, TOKEN = os.environ.get("QD_UP_KEY", ""), os.environ.get("QD_TOKEN", "")
DROP_REQ = {"host", "x-api-key", "authorization", "connection", "content-length", "proxy-connection", "keep-alive", "transfer-encoding"}
DROP_RES = {"connection", "transfer-encoding", "content-length", "keep-alive"}


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"      # 長さの分からない答え（流れてくる答え）は、つなぎを閉じて終わりを知らせる

    def log_message(self, *a):         # 何も書かない（道・ヘッダを記録に残さない）
        pass

    def relay(self):
        given = self.headers.get("x-api-key") or (self.headers.get("authorization") or "").removeprefix("Bearer ").strip()
        if not TOKEN or given != TOKEN or not self.path.startswith("/v1/"):
            self.send_response(401)
            self.end_headers()
            return
        n = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(n) if n else None
        head = {k: v for k, v in self.headers.items() if k.lower() not in DROP_REQ}
        head["x-api-key"] = KEY
        cls = http.client.HTTPSConnection if UP.scheme == "https" else http.client.HTTPConnection
        c = cls(UP.hostname, UP.port, timeout=900)
        try:
            c.request(self.command, self.path, body=body, headers=head)
            r = c.getresponse()
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in DROP_RES:
                    self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            while True:
                b = r.read1(65536)
                if not b:
                    break
                self.wfile.write(b)
                self.wfile.flush()
        except Exception:  # noqa: BLE001 — 上流の失敗：中身は出さない（鍵の付いたヘッダを例外の文に混ぜない）
            try:
                self.send_response(502)
                self.end_headers()
            except Exception:  # noqa: BLE001
                pass
        finally:
            c.close()

    do_GET = do_POST = relay


def main():
    if not KEY or not TOKEN:
        print("no key or token", file=sys.stderr)
        return 2
    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    s.daemon_threads = True
    print(s.server_address[1], flush=True)
    s.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
