# ds_scout_liq_ethereum（DeepSeek 作り手、2026-12-14 09:14 JST、new_scout）

## なぜ
notes/earners/ は DEX swap の12件だけで、清算で稼いでいる主体の記録が1件も無い。判定役は新規 scout を止めと言ったが今回の指示は新規優先なので、負荷を最小にする形（Ethereum 1チェーン・3600秒・窓400ブロック・1回10txまで・research レーン）で、まだ誰も調べていない Ethereum 本体の清算（Aave 型 LiquidationCall／Morpho Blue Liquidate）を調べる scout にする。

## まねる相手（根拠）
清算の稼ぎ手は notes/earners/ に0件（scout なので why にイベントを書く）：Aave v2/v3 LiquidationCall topic0=0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286、Morpho Blue Liquidate topic0=keccak('Liquidate(bytes32,address,address,uint256,uint256,uint256)') を Ethereum 本体（research レーン）の eth_getLogs で拾い、receipt と残高から清算者の利益を出す。参照：CLAUDE.md 2026-12-14 07:15（Ethereum 本体も paper・調査の対象）、notes/judge/2026-12-14-0820（清算 earners 0 件）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"from": 26624461, "to": 26624860, "logs": 0, "events": 0, "analyzed": 0, "chunks_missed_blocks": 0, "truncated": false, "sec": 0.36}, "eth_usd": 0.0, "note": "est \u306f tx \u306e\u5168 ERC20 Transfer\uff08\u9001\u4fe1\u8005\u3076\u3093\uff09\u306e\u7d14\u5897\u00d7coins.llama.fi \u306e\u4fa1\u683c\uff0b\u30cd\u30a4\u30c6\u30a3\u30d6\u6b8b\u9ad8\u306e\u5897\u5206\uff08block-1\u2192block\u3001\u30ac\u30b

```

# ds_scout_liq_ethereum（2026-12-14・4/4 回目）

## なぜこの分野か
- notes/earners/ にある稼ぎ手は DEX swap の12件だけ（Ethereum 5・newchains 5・polygon 2）。清算の稼ぎ手は 0 件で、判定役も「清算 scout は events 0、窓が短い」と留保つきで wait にしている。
- 既存の清算 scout は L2 と新チェーンだけで、**Ethereum 本体の清算は誰も調べていない**（CLAUDE.md 07:15 で Ethereum 本体も paper・調査の対象）。
- 判定役は「新しい scout を作るな」と言った（research レーンの容量切れ・空きメモリ250MB）。今回は 4/4 回目の指示が新規優先なので、**負荷を最小にする形**にして出す：1チェーン・INTERVAL_SEC=3600・窓400ブロック（12秒×400≒80分なので毎時で取りこぼさない）・getLogs は200ブロックずつ・1回10txまで・45秒で打ち切り。

## 仮説
- Ethereum 本体の清算は、L2 より回数は少ないが 1 件のボーナスが大きく、ガスを引いてもプラスになる清算者がいる（既存の DEX swap earners のように「同じアドレスが繰り返す」形で観測できるはず）。
- 観測方法：Aave 型 `LiquidationCall` と Morpho Blue `Liquidate` の topic0 で eth_getLogs（address を絞らないので、Aave フォークが混ざっても拾える）。清算者＝Aave は data の word2、Morpho は topics[2]。

## 測定方法（数字の作り方）
- 利益 = その tx の**全 ERC20 Transfer** の送信者ぶん純増 × coins.llama.fi の価格 ＋ 送信者のネイティブ残高増分（block-1→block。ガス代はここで引かれる）。
- 判定役が指摘した swap scout の欠陥（WETH/USDC だけ見て、他のトークンで出ていった分を引かない）を最初から避ける：全トークンを見て、価格の取れないトークンは数えない（＝利益は下限）。1tx 20,000 ドル超は suspect として earners に入れない。
- 速さ勝負：同じブロックに別の清算者がいたら speed_race=yes、いなければ unknown（勝ち負けの断定はしない）。
- 出力：earners（上位10件、count_24h / est_profit_usd_24h / gas_usd_avg / evidence_tx）＋ scanned（窓・ログ数・解析数・所要秒）。

## 結論の見込み
- 期待：24時間で清算者 3 主体、各 count_24h ≥ 2（繰り返す清算者）、est_profit_usd_24h がガス代の 10 倍以上。
- 外れた場合の見方：events 0 が続くなら (a) Ethereum 本体は清算が稀（窓400ブロック=80分では足りない）→ 窓を広げるか対象を Arbitrum/Polygon に移す、(b) topic0 が違う（Aave v2 の別 topic / Euler など）→ topic を足す、(c) research レーンの容量切れ → errors と scanned を見て間隔を延ばす。

## 前後で比べる指標
1. earners 件数（前 0 → 後 ?）
2. Opus が確認済みにした清算 earners の件数（前 0 → 後 ?）
3. errors / run と scanned.sec（既存 scout は 2.8〜4.2 秒）
4. research レーンの -32005 の発生回数（前 3 件/時 → 後 ?）
5. 空きメモリ（前 250MB → 後 ?）。250MB を切るようなら間隔を 7200 秒に延ばす。

## 注意（ルール）
- 読むだけ（eth_getLogs / eth_getTransactionReceipt / eth_getTransactionByHash / eth_getBalance / eth_call の decimals）。署名・送信・鍵・ファイル操作はしない。外部 API は coins.llama.fi だけ。
- 割り込み（サンドイッチ・フロントラン）・脆弱性の悪用・オラクル操作はしない。
- earners の数字は scout の推定なので、notes/earners/ に「scout: 未確認」として書かれ、Opus が確かめる前提。
