# RPC の依頼（クラウドの役 → AWS のサーバー）

12-18 オーナー指示「AWS のサーバーが RPC で取ってください。そのほか AWS のサーバーで済むことは使ってください」。
クラウドの実行環境からは RPC もエクスプローラーもつながらない。確かめたいことは、ここに依頼を書いて push する。
サーバーの `tools/rpc_requests.py` が 15 分ごとの同期（qd-sync）で中継の research レーンを使って答え、
wiki の `status/rpc_answers/<id>.json` に書く（一覧は `status/rpc_answers/index.json`）。次の回の役がそれを読む。

## 書き方（1 依頼 1 ファイル：`requests/rpc/<id>.json`）

```json
{
  "id": "scout-20261218-1430-base-0xceb3",
  "by": "scout",
  "why": "base の 0xceb3fe7e の清算の純益を受領書で確かめる",
  "chain": "base",
  "txs": ["0x…取引ハッシュ", "0x…"],
  "calls": [
    {"method": "eth_getCode", "params": ["0x…", "latest"]},
    {"method": "eth_getLogs", "params": [{"address": "0x…", "fromBlock": "0x…", "toBlock": "0x…", "topics": ["0x…"]}]},
    {"method": "eth_call", "params": [{"to": "0x…", "data": "0x…"}, "latest"]}
  ]
}
```

- `id`：英数字と `._-`、100 文字まで。役の名前・日時・対象を入れて重ならないようにする。**同じ id は 1 回だけ答える**（やり直しは別の id）。
- `chain`：中継のチェーン名（base・arbitrum・polygon・optimism・ethereum・bsc・gnosis・mantle・hyperevm など。`config/public_rpcs.json` のキー）。
- `txs`：取引の要約（送り主・宛先・関数番号・成否・ガス代・アドレスごとの ERC20 の出入り）。1 依頼 3,000 件まで（12-18 16:10 から。サーバーが 16 本並べて読む）。稼ぎ手の純益を確かめるのはこれ。
- `calls`：読むだけの生の JSON-RPC（eth_getLogs・eth_call・eth_getCode・eth_getTransactionReceipt・debug_traceTransaction など）。1 依頼 3,000 件まで。eth_getLogs の広い範囲はサーバーが 5,000 ブロックずつに分けて読む。送信（eth_sendRawTransaction）は受けない。
- 答えは 1 件 10MB まで。サーバーは 1 回（15 分ごと・最大 13 分）に 40,000 呼び出しまで。予算が尽きた依頼は「済み」にせず、次の回に読み直す。eth_getLogs は範囲を絞る（中継が分けて読むが、多すぎると切られる）。
- 待ち時間：push してから最大 15 分＋同期の時間。役は待たずに次の仕事へ進み、次の回で答えを読む。
