# ds_scout_dex_swap_arbitrum（DeepSeek 作り手、2026-12-14 08:52 JST、fix_unit）

## なぜ
Opus の判定（2026-12-14 08:20）で、この scout の 8121.71 ドル等は WETH/USDC だけを足し、他のトークン流出を引いていない偽の利益と指摘された。新しい scout を増やさず、まずこの単位を全 ERC20 純増・ガス実測・1000 ドル超 suspect 分離に直し、前後の数字を比べられるようにする。

## まねる相手（根拠）
notes/judge/latest.md（2026-12-14 08:20、Opus）が ds_scout_dex_swap_arbitrum の 0xa23a2df1… 8121.71 ドル・0xd7cca20c… 1675.77 ドルを偽の利益と判定。notes/earners/ の arbitrum 3 件も未確認。修正はその指摘（全 ERC20 の純増確認、他トークン減少の除外、1000 ドル超は suspect）に従う。

## 試運転の結果
```
{"earners": [], "scanned": {"from": 533079774, "to": 533079798, "swap_logs": 8, "candidate_txs": 8, "analyzed": 0, "hist_addresses": 0, "elapsed_sec": 0.35}, "skipped_other_token": 0, "skipped_wrap": 0, "suspects": [], "opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "eth_usd": 1471.98, "note": "earners\u306fhist\u306e24h\u5b9f\u6e2c\u3002WETH/USDC/USDC.e/USDT\u4ee5\u5916\u306eERC20\u7d14\u5897\u304c\u3042\u308c\u3070\u9664\u5916\uff08\u901a\u5e38\u30b9\u30ef\u30c3\u30d7\u8aa4\u

```

# ds_scout_dex_swap_arbitrum の修正（2026-12-14）

## 仮説
これまでの 9798.67 ドル（0xa23a2df1 の 8121.71 ドル、0xd7cca20c の 1675.77 ドル）は、tx.from の WETH と USDC の増減だけを足し、同じ取引で出ていった他のトークンを引いていないため、普通の大口スワップを裁定と誤認したもの。全 ERC20 の純増を見て、WETH/USDC 以外の増減がゼロの取引だけを採用すれば、偽の利益は消えるはず。

## 測定方法
- research レーンで Arbitrum の Swap ログ（Uniswap V3 型・V2 型）を 25 ブロック読み、同一 tx に 2 回以上 Swap があるものを候補にする。
- receipt の全 ERC20 Transfer を tx.from と tx.to の合計でトークン別に純増計算。
- WETH・USDC・USDC.e・USDT 以外の純増が 1 つでもあれば skipped_other_token として除外。WETH の Deposit/Withdraw を含む tx は skipped_wrap。
- 純益 = WETH/stable の純増×価格 − 実測ガス（gasUsed×effectiveGasPrice＋l1Fee）。価格は coins.llama.fi。
- 1000 ドル超は suspects に分離し earners に入れない。
- race は同じブロックで同じプールを触った「採用条件を満たす」tx どうしだけを比較（他が非該当なら unknown）。

## 結論の見込み
偽の巨額利益は 0 件になり、earners は 0.01〜数十ドルの再現性のある主体だけになる。opportunities と est_net_usd は以前より大幅に小さくなるが、それは誤認の除去であり、下振れではなく精度の改善。

## 前後で比べる指標
| 指標 | 変更前 | 変更後（次の run） |
|---|---|---|
| est_net_usd | 9798.67 | suspect 除外後の合計 |
| 最大単発 | 8121.71 | earners 内の最大 |
| suspect | 概念なし | 0 を期待 |
| skipped_other_token | 0 | candidate の大半 |

## 注意
- ネイティブ ETH の増減はブロック末尾残高の混入を避けるため使わない（下限）。
- 利益トークンが WETH/stable 以外の裁定は取りこぼす（下限）。
- サンドイッチ・フロントランはしない。

