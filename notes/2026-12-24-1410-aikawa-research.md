# 偵察役のまとめ 2026-12-24 13:19〜14:10 JST（scout-pc）

## 仕分けた件数
流し見の続き 6,187 件（2,322 組・34 チェーン、深掘り候補 0 組）、research の答え 85 件（58 組）、判定の本文が無かった 130 契約の受領書 250 件、ETH+ の償還の受領書 177 件。流し見の 6,187 件はサーバーの値での仕分けで、受領書は読んでいない。250 件は流し見の当たりから選んだので、6,187 件と重なることがある。

## research の単位
132 本（最新の結果に取引ハッシュなし 83 本）。新しい取引 85 件を 15 チェーンで読んだ。まねる相手 0。

## DefiLlama
index.json：chains_done_this_round 461／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,163、protocols_with_candidates 171。この回に見た行・仕組みは表の 7 行（protocols/llama-20261224-1410-lst-instant-rest-and-psm）。

## 深掘り
| 相手 | 結論 |
|---|---|
| ethereum ETH+ の償還の裁定 | まねない（earners/2026-12-24-ethereum-ethplus-redeem-arb） |
| bsc 0x49b23007 の asBNB の輪 | まねない（1 件の残り 約 0.000025 BNB） |
| ethereum の輪 6 契約（0xa1bf34ef ほか） | まねない。流し見の推定は大きいが、読んだ輪の手元の残りは 1 件 0.0003 ETH 未満（ledger/batch-20261224-1342-scout-pc-unjudged） |
| avalanche 0x9d13854f | まねない（投票の分配の受け取りとみられる。ledger/avalanche-0x9d13854f） |

## 次に作る上位
無し（証拠のある候補は 0 件）。

## 未確認・失敗
- BSC の古いログは公開ノードでもサーバーの依頼でも断られた（asBNB・0x49b23007 の借り入れ・交換口・プールの 5 依頼、全呼び出しがエラー）。
- axis-basket-issue-redeem は ETH+ だけ見た。残りは上のノートの未確認の行。
- 新しい道具：scout_batch_unjudged（通しでは動かしていない。同じ処理の下書きで測った）・scout_batch_ethplus（動かした）。
- pytest はこの回は流していない。bots は変えていない。
