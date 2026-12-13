# ds_scout_dex_swap_newchains（DeepSeek 作り手、2026-12-14 08:16 JST、new_scout）

## なぜ
既存の scout は arbitrum・base・bnb・optimism・polygon の5チェーンだけで、linea・scroll・ink・soneium・unichain・worldchain はまだ誰も調べていない。notes/earners/arbitrum-0xd7cca20c.md の multi-hop DEX swap の手口を競争の少ない新しいチェーンへ広げ、送信者の残高増分（実測）で稼ぎ手を見つける。

## まねる相手（根拠）
notes/earners/arbitrum-0xd7cca20c.md（0xd7cca20cdfe3755cd0b449422b2c8c20e239e846・multi-hop DEX swap・est 1675.77 USD/24h・2026-12-14）、notes/earners/base-0x025a9c98.md（0x025a9c987abc1d04f15335e0d2f8dde3e246a7ae・Uniswap v3 型の循環 swap）。scout なので調べるイベントは Uniswap v2「Swap(address,uint256,uint256,uint256,uint256,address)」・v3「Swap(address,address,int256,int256,uint160,uint128,int24)」・v4 PoolManager「Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)」と ERC20 Transfer。呼んでいる関数（router/executor）はまだ未特定で、次の回に receipt から特定する。

## 試運転の結果
```
{"errors": 1, "opportunities": 18, "positive": 1, "est_net_usd": 41.63328, "earners": [{"chain": "ink", "address": "0x094176c8b1f008f1cce92c745b9af568e5b2452b", "contract": null, "method": "multi-hop DEX swap\uff08Swap \u30ed\u30b0 1 \u4ef6\u306e tx\uff09\u3002\u5229\u76ca\uff1dtx.from \u306e\u30cd\u30a4\u30c6\u30a3\u30d6\u6b8b\u9ad8\u5897\u5206\uff0bERC20 Transfer \u7d14\u5897\u00d7\u4fa1\u683c\u2212\u5b9f\u6e2c\u30ac\u30b9", "count_24h": 1, "est_profit_usd_24h": 41.759587, "gas_usd_avg": 0.000

```

# 2026-12-14 08:40 ds_scout_dex_swap_newchains（新しい scout）

## 仮説
notes/earners/arbitrum-0xd7cca20c.md と notes/earners/base-0x025a9c98.md、ds_scout_dex_swap_arbitrum の結果から、
「同じ送信者が multi-hop DEX swap を繰り返して利益を出す」手口は arbitrum・base・bnb・optimism・polygon で確認できている。
まだ scout の無い L2（linea・scroll・ink・soneium・unichain・worldchain）にも同じ手口の稼ぎ手がいるはずで、
そこは監視者が少ない＝まねる余地があると見る。0→1 ではなく、既存の手口をチェーンを変えて広げる。

## 測定方法
- research レーンの中継だけで eth_blockNumber / eth_getLogs / eth_getTransactionByHash / eth_getTransactionReceipt / eth_getBalance / eth_call(decimals) を読む。送信・署名・鍵・ファイル操作はしない。
- Swap ログ（v2 / v3 / v4 PoolManager）を直近 300 ブロック読み、tx ごとに件数を数える。
- 利益：tx.from のネイティブ残高（block-1 と block）の増分＝ガス込みの実測、＋ receipt の ERC20 Transfer のうち tx.from の純増 × 価格（coins.llama.fi）と decimals()。価格が取れないトークンは数えない（＝下限）。
- 速さ：同じ block で利益プラスの他送信者がいれば transactionIndex の小さい方を「先」とする（yes/no/unknown）。割り込みはしない。
- 24h の回数・利益は state.hist の実測（初回は 24h 未満＝下限）。同じ送信者が同じ block に複数 tx を出した場合は残高差を 1 本にだけ計上（block_done）。

## 結論の見込み
- 稼ぎ手が出れば、その tx の receipt を読み、呼んでいる関数（router / executor 契約）を特定して paper 単位の候補にする（次の回）。
- 出なければ「これらのチェーンでは Swap ログ上の稼ぎ手が薄い」と記録し、次は keeper 報酬（誰でも呼べる harvest / poke）の scout に移る。

## 前後で比べる指標
- 前：scout の対象チェーンは 5（arbitrum/base/bnb/optimism/polygon）。est>0.05 の earners が出たチェーンは 3。
- 後（3 回＝約 90 分後）：対象 +6 チェーン。est>0.05 の earners が出たチェーン数、count_24h>=3 の相手の数、logs_errors（0 が良い）、unvalued_tokens（少ないほど推定が当たる）。
- 悪い印：6 チェーンすべて logs_errors、または analyzed 0 が 3 回続く。

## 注意（未確認）
- unichain/ink/soneium/worldchain は coins.llama.fi のチェーン名が違うと価格が取れず、利益が 0 に見えることがある（その場合は unvalued_tokens に出る）。次の回で対応を確かめる。
- v4 PoolManager の Swap 署名は 1 つの候補で読んでいる。ログが 0 件なら署名違いを疑う（topic0 は keccak で実行時に計算しているので、署名を直せば通る）。

