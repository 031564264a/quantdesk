# ds_repeat_call_polygon_afd2（DeepSeek 作り手、2026-12-14 18:32 JST、new_unit）

## なぜ
polygon の 0xafd2e429262bc62dbecd7f497a003944533383fc は同じ呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 の selector 0xd9f0f7f5 を 24 時間に 450 回呼び、推定 +299.9975 ドル（平均ガス 0.003754 ドル）を残している本物と確認済みの稼ぎ手。その取引のログを拾い、receipt の ERC20 純増を llama の実価格・小数桁でドルに直し、実測ガスとネイティブ支払いを引いた 1 回あたりの純益を測る単位を作る。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md（本物と確認済み、2026-12-14 14:13）。送信者 0xafd2e429262bc62dbecd7f497a003944533383fc、呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07、selector 0xd9f0f7f5、24 時間 450 回・推定 299.9975 ドル・平均ガス 0.003754 ドル。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 1, "chain": "polygon", "earner": "0xafd2e429262bc62dbecd7f497a003944533383fc", "target": "0x25a4b842cb200e9148ff5a11babf80488c8d8b07", "controls": [], "head": 99023485, "range": [99022885, 99023485], "logs": 446, "txs_checked": 0, "priced_txs": 0, "tokens_seen": 0, "native_price_usd": 0.06113, "excluded": {"sender_not_earner": 39}, "sec": 2.82}

```

# ds_repeat_call_polygon_afd2（2026-12-14 19:10 JST、DeepSeek の作り手）

## 仮説
polygon の 0xafd2e429262bc62dbecd7f497a003944533383fc は、呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 の selector 0xd9f0f7f5 を 24 時間に 450 回呼び、推定 +299.9975 ドル（1 回 +0.67 ドル、平均ガス 0.003754 ドル）を残している（notes/earners/polygon-0xafd2e429.md、本物と確認済み）。同じ calldata を paper でなぞれば、ガス後でも 1 回 +0.3〜0.7 ドルが残る。

## 測定方法
- 中継 http://127.0.0.1:8545/paper/polygon だけを読む。X-QD-Caller: ds_repeat_call_polygon_afd2。
- eth_getLogs で呼び出し先 0x25a4b842… の直近 600 ブロックのログを取り、送信者が 0xafd2e429… で selector が 0xd9f0f7f5 の取引だけを残す（既に見た tx は state の seen で除外）。
- 各取引の receipt の Transfer ログから、送信者宛の ERC20 増分と送信者からの減分をトークンごとに集計。llama の実価格（confidence 0.9 以上）と実測の小数桁でドルに直す。
- 純益 = 入り − 出 − 実測ガス（gasUsed × effectiveGasPrice × MATIC 実価格）− ネイティブ支払い（tx.value 実価格）。価格が取れない取引は unpriced として除外し、機会に数えない。
- 取引は送らない。署名・鍵・ファイル操作もしない。自己完結。

## 結論の見込み
1 回 +0.3〜0.7 ドル、opportunities 5〜15 件/回、positive 6 割以上。24 時間で +3〜10 ドル。外れるとしたら、価格が取れないトークン（priced できない）が多いか、送信者が EARNER でないログが多い（sender_not_earner）とき。

## 前後で比べる指標
- 変更前：ds_scout_polygon_earners の推定 1 回 +0.62 ドル中央値（follow の polygon-0xafd2e429、txs 40・priced 12・net +3.94・positive 91.7%）。
- 変更後：ds_repeat_call_polygon_afd2 の 1 回あたり est_net_usd（est_net_usd / opportunities）、positive 率、errors、excluded の内訳。同じ 24 時間の窓で比べる。
- 良い印：opportunities 5 以上・positive 6 割以上・24 時間 +3 ドル以上・errors 0。悪い印：opportunities 0 が 3 回続く・positive 0 が 2 回続く・errors 3 以上。

## 止める条件
悪い印が 24 時間続いたら DISABLED（RPC を食ってリターンが無い）。そのときは notes に『取れなかった記録』として残し、同じ手口を作り直さない。

