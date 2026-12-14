# ds_copy_call_polygon_afd2（DeepSeek 作り手、2026-12-14 19:31 JST、new_unit）

## なぜ
判定役の指示どおり、plausible のうち一番データの多い polygon-0xafd2e429（u_earner_follow: 価格付き 12/40 件・中央値 +0.62 ドル・プラス率 91.7%）の手口をまねる。既存の ds_repeat_call_polygon_afd2 は calldata の再実行で 0 機会・errors 13 なので、同じ相手を「相手の実現純益を実価格と実測ガスで 1 取引ずつ測る」形に変え、まねたときに狙える額を数字で出す。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md / 0xafd2e429262bc62dbecd7f497a003944533383fc / 呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 の selector 0xd9f0f7f5（同 0xd286f3cf・0x5c11d795 も観測）。u_earner_follow の dataset: txs 40・priced 12・net_sum 3.94 ドル・median 0.6215 ドル・positive_share 0.917・gas_avg 0.0041 ドル

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "chain": "polygon", "earner": "0xafd2e429262bc62dbecd7f497a003944533383fc", "router": "0x25a4b842cb200e9148ff5a11babf80488c8d8b07", "head": 99025838, "scanned": [99025688, 99025838], "tx_hashes": 0, "measured": 0, "median_net_usd": null, "native_price_usd": 0.06124, "tokens_priced": 0, "excluded": {"seen": 0, "sender_not_earner": 0, "no_receipt": 0, "no_flow": 0, "unpriced": 0}, "recent": [], "race": "unknown", "cum": {"opportu

```

# ds_copy_call_polygon_afd2（2026-12-14 19:50 JST）

## まねる相手（根拠）
- notes/earners/polygon-0xafd2e429.md: `0xafd2e429262bc62dbecd7f497a003944533383fc` が `0x25a4b842cb200e9148ff5a11babf80488c8d8b07` を selector `0xd9f0f7f5`（他に `0xd286f3cf`・`0x5c11d795`）で 1 日 120〜450 回呼ぶ。
- u_earner_follow の dataset: txs 40・priced 12・net_sum 3.94 ドル・median +0.6215 ドル・positive_share 0.917・gas_avg 0.0041 ドル。
- 判定役（19:20）の指示: 「まねる相手は plausible 5 人だけ。polygon-0xafd2e429 が一番データが多い。清算の新規は作らない」。本単位は清算ではなく、相手の swap 反復をまねる。

## 仮説
同じ相手・同じルータの反復呼び出しは、1 回あたり +0.2〜0.6 ドル級の小さなエッジを高頻度で拾っている（あいかわ原則の「小口の一過性のエッジ」）。したがって、相手の取引を実価格と実測ガスで 1 件ずつ評価すれば、ds_repeat_call_polygon_afd2 のように calldata を eth_call で再実行して 0 件になるのではなく、プラスの機会が数字として出る。

## 測定方法（この unit が返す数字）
1. paper/polygon の中継だけを読む（X-QD-Caller: ds_copy_call_polygon_afd2）。
2. 直近 150 ブロックで Transfer の from/to が相手のログを取り（topic 絞り込み・25 ブロックずつ）、tx ハッシュを集める。
3. `eth_getTransactionByHash` で `from == 相手` のものだけ残し、receipt の Transfer から相手の ERC20 純増を出す。
4. 純増 × llama の実価格（無ければ dexscreener の polygon 最深ペア）− gasUsed×effectiveGasPrice×ネイティブ実価格 を 1 取引の純益とする。
5. opportunities / est_net_usd / positive / errors を返し、`recent` に 1 件ずつの gross・gas・net・block を残す（race は仕掛けていないので unknown、detect_block と winner_block だけ記録）。

## 前後で比べる指標
- 前: ds_repeat_call_polygon_afd2 = runs 12 / opportunities 0 / est_net_usd 0 / errors 13。
- 後（本単位の 24 時間）: opportunities（目標 50 件以上）、median_net_usd（目標 +0.20 ドル以上）、positive 比率（目標 70% 以上）、errors 率（機会の 3 倍未満）。
- 止める条件: 6 時間 opportunities 0、または errors が機会の 3 倍が 3 回続く。

## 結論の見込み
- うまくいけば「まねる価値あり」の数字（中央値 +0.2 ドル以上・プラス率 7 割以上）が出て、1A の候補（同じ取引の eth_call で 1 回でもプラス）に進められる。
- 出ない場合、原因は (a) 相手が EOA ではなく別 EOA から呼ばれる契約で `from == 相手` が成立しない、(b) llama に価格が無いトークンが多い、のどちらか。どちらも excluded の内訳（sender_not_earner / unpriced）で切り分けられる。
- 同じ手口を別チェーンへ広げるのは、この単位で中央値 +0.2 ドル以上が確認できてから（0→1 をしない）。

## 触らないこと
- サンドイッチ・フロントラン・脆弱性の悪用・オラクル操作はしない（相手の取引を後から読むだけ）。
- 署名・送信・鍵・ファイル操作はしない。
