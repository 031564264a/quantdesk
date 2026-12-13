# runner（取りまとめ役）
小さな paper bot（単位）を1プロセスで多数動かす。1単位 = `bots/<name>/unit.py`（自己完結）。
- unit.py の決まり：`INTERVAL_SEC`、`ENABLED`、`step(state) -> dict`（成績：opportunities / est_net_usd / positive / errors ＋任意の最新値）。
- 1市場1単位でなくてよい：1つの unit.py が複数の市場を一度に見てよい（同じチェーンは multicall でまとめて読む）。
- 成績表：`runner/scoreboard.json` → wiki `status/runner.scoreboard.json`。
- RPC は中継経由のみ（`http://127.0.0.1:8545/<paper|research>/<chain>`）。機会の少ない単位は INTERVAL_SEC を長く（600〜3600）。
- 鍵が必要な単位は環境変数で受け取る（runner の起動スクリプトが Secrets Manager から読む）。
- 中継に名乗る：リクエストに `X-QD-Caller: <bot名>` ヘッダを付ける（誰がどのチェーンを何回読んだかを中継が数え、wiki `status/relay_stats.json` に出る）。
- 中継が知っているチェーンの一覧：`curl -s http://127.0.0.1:8545/ | jq .chains`（公開ノードは config/public_rpcs.json、毎日 chainlist から作り直す）。
