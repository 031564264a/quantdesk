# ds_scout_dex_swap_ethereum（DeepSeek 作り手、2026-12-14 08:31 JST、new_scout）

## なぜ
notes/earners の稼ぎ手は L2 の Swap 由来（soneium・scroll・ink・optimism）だけで、Ethereum 本体の稼ぎ手は 0 件のまま。Ethereum は paper・調査の対象なので（CLAUDE.md 07:15）、同じ測定方法を Ethereum 本体の Uniswap V2/V3 Swap に広げ、MEV・アトミック裁定で繰り返し利益を出すアドレスを見つける。

## まねる相手（根拠）
scout のため earner_evidence の代わりに調査対象を書く：research/ethereum の Uniswap V2 Swap(address,uint256,uint256,uint256,uint256,address) と Uniswap V3 Swap(address,address,int256,int256,uint160,uint128,int24) のログ（topic0 は Crypto.Hash.keccak で計算）＋receipt。測定方法は notes/earners/ink-0xb143f6ca.md・scroll-0x9f034ddd.md（ds_scout_dex_swap_newchains）と同じ『tx 前後の実残高差−実測ガス』。

## 試運転の結果
```
{"errors": 0, "opportunities": 4, "positive": 2, "est_net_usd": 56.21278, "earners": [{"chain": "ethereum", "address": "0x29c81e5abefb1fd2d58c3e8d74cc690cefdc9848", "contract": "0x29c81e5abefb1fd2d58c3e8d74cc690cefdc9848", "method": "multi-hop DEX swap\uff08Swap \u30ed\u30b0 \u5e73\u5747 7.0 \u4ef6\u306e tx\uff09\u3002\u5229\u76ca\uff1d\u547c\u3073\u51fa\u3057\u5148\u306e\u5951\u7d04 \u306e\u30cd\u30a4\u30c6\u30a3\u30d6\u6b8b\u9ad8\u5897\u5206\uff0bERC20 Transfer \u7d14\u5897\u00d7\u4fa1\u683c\u

```

# ds_scout_dex_swap_ethereum（scout）2026-12-14 09:10 JST

## 仮説
notes/earners/ にある稼ぎ手は L2 の Swap 由来（soneium 0xc50e9912・scroll 0x9f034ddd・ink 0xb143f6ca・optimism の裁定疑い）だけで、Ethereum 本体の記録が 0 件。Ethereum 本体は paper・調査の対象（CLAUDE.md 2026-12-14 07:15）なので、同じ測定方法（Swap ログ→tx 前後の実残高差−実測ガス）を Ethereum に広げれば、MEV・アトミック裁定の常連（繰り返し利益を出すアドレス）が見つかるはず。Ethereum はガスが高いので、プラスと出たものは L2 より確度が高い。

## 測り方（実測のみ）
- research/ethereum で head から 5 ブロック（だめなら 3→2→1）の Uniswap V2/V3 Swap ログを取る。topic0 は Crypto.Hash.keccak で計算（既知の 0xd78ad95f…／0xc42079f9… と一致することを確認済み）。
- Swap ログの多い tx を最大 4 件 receipt で読み、tx.from のネイティブ残高（block−1 と block）と ERC20 Transfer 純増を実測。価格は coins.llama.fi、ガスは gasUsed×effectiveGasPrice×ETH 価格で引く。
- tx.from が 0 以下なら、呼び出し先の契約（tx.to、コードあり）の残高差でも測る（executor 契約が利益を持つ型の MEV を拾うため）。
- 1 tx 20,000 ドル超は会計ノイズとして捨てる。価格の取れないトークンは数えない（利益は下限、unvalued_tokens に残す）。
- 24h の履歴から (アドレス) ごとに件数・合計利益・平均ガスを出し、上位 10 件を earners に。

## 結論の見込み
- うまくいけば 1〜2 時間で Ethereum の常連アドレスが 1〜3 件出る（1 回 5 ブロックでも主要裁定 bot は毎分動いているため）。
- 出ない場合の理由は 3 つに切り分けられる：getLogs が公開ノードで失敗（logs_errors）／利益が tx.from でも tx.to でも残らない（ビルダーへの支払い型）／サンプルが少なすぎる。

## 前後で比べる指標
- Ethereum 由来の earners 件数：前 0 件 → 後 ?（良い印：24h で 2 件以上）
- positive / opportunities（良い印：0.15 以上。Ethereum はガスが高いので低くても意味がある）
- est_net_usd 合計、gas_usd_avg、logs_errors.ethereum（悪い印：3 回連続で earners 0 件）

## 注意・限界
- これは scout。数字は未確認で、判定役（Opus）が earners ノートの数字を確かめる前提。
- 割り込み（サンドイッチ・フロントラン）はしない。見つけた主体の手口をまねる単位を作る場合は、速さ勝負なら race/detect_block/winner_block を出す単位にする。
- 次の回で ds_scout_l2_liq_aave の直し（coverage・archive 分類・清算者の transactionIndex 記録）を先に行う。この回は新規作成を優先した（1/4 回目）。
