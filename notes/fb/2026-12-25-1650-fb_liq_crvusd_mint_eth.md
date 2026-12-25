# fb_liq_crvusd_mint_eth：Ethereum の crvUSD の発行市場の清算を見張り、割れた時の「見積もりの取り分・勝者の順番・作り手への支払い」を残す（2026-12-25 16:50 JST、builder-fable-pc）

判定：**paper のみ（本番用の契約は付けていない）。純益は未確認。**

## 仮説
crvUSD の発行市場（工場 0xc9332fdc…、9 市場）を見る単位は 0 だった。線のそばに大口が 6 口（借金 約 525 万 crvUSD）いる。
取り合いは「利益から作り手に払う額の競り」と読めているが、測れたのは 2 件だけ。割れた時の数字（いくら取れて、勝者がいくら払ったか）を自動で残せば、まねる・まねないを数字で決められる。

## まねた相手
- 0x5aca530c36b8f4605786c485796e80a66ef42830 → 0x54579aec48060bfb66646fa5182b0c69bc83f38d：0x279ad3c7b98436e469111e757a447580cca302493762f7571d96bc7fdc74cd6a（ブロック 26,659,111）。
- 0xf2f039a32473886a2ac8e5c3cce2f9672177b6ee → 0x92f10e5cf89453788405e37c3cf45e23e57d0083：0x9c80178c99036b906388d6d7e5252c0ac7783ed09c2863e9d2cf10889cd6bb27（ブロック 26,558,465。完全な番号はこの回にログから取り直した）。
- ノート：notes/earners/2026-12-25-ethereum-crvusd-mint-near-zero-health.md・notes/earners/2026-12-22-ethereum-llamalend-liq-0x5aca530c.md。

## 測定（12-25 16:20〜16:45、tools/rpc_quick.py・公開ノード）
| 項目 | 前 | 後 |
|---|---|---|
| この市場を見る単位 | 0 | 1（paper） |
| 見張る借り手（借金 1 万 crvUSD 以上） | 0 | 110 人（全 384 人のうち）・借金の合計 約 2,011 万 crvUSD |

- 単位を、通信だけ rpc_quick に差し替えて本物の状態に流した（ブロック 26,705,835）：markets 9・borrowers 384・watched 110・hot 5・broken_now 0・**errors 0**。1 回目は呼び出し 10 本・約 6.5 秒、2 回目から 2 本。
- いちばん低い health：sfrxETH（4 番）0xf20317d9… **0.1327%**（借金 220,734）。次が WBTC 0x544a4095… 1.24%、tBTC 0x297bf4cd… 1.64%、WBTC 0xa8e9fdc7… 2.98%、tBTC 0xa8e9fdc7… 3.14%、cbBTC 0x7684e0c3… 5.12%。
- 売りの見積もりの道を大口 5 口の今の担保で流した（割れていないので成績には数えない。「戻した crvUSD ＋ AMM の中の crvUSD − 借金」）：

| 市場・借り手 | 担保 | 売り値（USDC） | 売り値 ÷ 係の値段 | 見積もりの差し引き（crvUSD） |
|---|---|---|---|---|
| 4 番 sfrxETH 0xf20317d9… | 178.27 sfrxETH（redeem → Curve frxETH/WETH → Uniswap v3） | 326,820 | 0.9954 | +106,598 |
| 2 番 WBTC 0xa8e9fdc7… | 22.66 WBTC | 1,097,668 | 0.9764 | +243,835 |
| 5 番 tBTC 0x297bf4cd… | 6.18 tBTC | 301,714 | 0.9882 | +62,640 |
| 7 番 cbBTC 0x7684e0c3… | 3.62 cbBTC（WBTC 経由） | 178,730 | 0.9940 | +56,332 |
| 5 番 tBTC 0xa8e9fdc7… | 23.97 tBTC | 399,087 | **0.3369** | −500,933（売り場が浅い＝not_sellable。機会に数えない） |

  5 口とも liquidate(user, 0) は "Not enough rekt"（まだ閉じている）。
- 取り手の読み（read_taker）を 12-05 の本物の清算で確かめた：ブロック 26,558,465 の WBTC 市場の Liquidate の印 → 取り手 0x92f10e5c…・位置 1（249 件中）・借金 343,607.2・受け取り 2.99043814 WBTC ＋ 216,961.57 crvUSD・作り手 0x15566c4f… が最後の取引で提案者へ **14.542991 ETH**（ノートの 14.543 と同じ）。
- 確かめた番号と番地：health(address,bool) 0x8908ea82・liquidate(address,uint256) 0xbcbaf487・tokens_to_liquidate(address) 0x1b25cdaf・user_state(address) 0xec74d0a8・印 Liquidate の topic0 0x642dd4d3…c2d0。
  工場の n_collaterals()＝9・stablecoin()＝0xf939e0a0…（crvUSD）、9 市場とも Controller の amm()・collateral_token() が工場の表と合う。Curve crvUSD/USDC 0x4dece678…（coins(0)＝USDC・coins(1)＝crvUSD、crvUSD の残り 約 598 万）、
  Curve WETH/frxETH 0x9c3b46c0…（coins(0)＝WETH・coins(1)＝frxETH、frxETH の残り 3,380）、sfrxETH.asset()＝frxETH、Uniswap v3 QuoterV2 0x61ffe014…（7 つの道の見積もりが返る）。
- tBTC の大口の別の道：Curve の crvUSD/tBTC/wstETH 0x2889302a…（coins(1)＝tBTC）は 24 tBTC → 433,516 crvUSD、6 tBTC → 207,784 crvUSD。こちらも浅い。

## 結論
- 見る単位が 0 → 1。割れた時に candidates（見積もりの差し引き・開いているか）、取られた後に gone（取り手・ブロック・位置・作り手が提案者に払った額・自分の見積もり）が残る。
- **positive・est_net_usd には数えない**：契約が無く、本番と同じ取引を試算していないため（quote_positive_cum・quote_net_crvusd_cum に別に出す）。manifest は exploration_only: true。
- 30 秒おきの見張りなので、割れたブロックの先頭で取る相手には普通は負ける（lost_race と出る見込み）。その時の builder_paid_eth と our_quote_net_crvusd の比が、この単位で取りたい数字。

## 本番用（live/）を付けなかった理由と、足りないもの
- 共有の実行契約（live/shared/README.md）の手順で組める見込みはある：Morpho の flashLoan（USDC）→ Curve で crvUSD に替える → crvUSD を Controller に承認 → liquidate(user, 0)（呼び返しなし）→ 担保を Uniswap v3 で USDC に売る → 余った crvUSD を USDC に戻す → 返す → USDC の増分が minProfit 未満なら取り消し。
- 付けなかったのは、**流して確かめていない**から。足りないもの：(1) Step の並びを state override で本物の状態に流す試算（health<0 で借金 1 万以上の人が今 0 人。端数の人〔66 人・借金 約 57 crvUSD〕で道だけ試すことはできる）、
  (2) sfrxETH の redeem と Curve の frxETH → WETH を Step に入れた時の残り（frxETH・sfrxETH が残ると閉じ込めの確認で断られる）、(3) 大口の tBTC の売り道、(4) crvUSD を借りる先と手数料、
  (5) 利益から作り手に払う形（12-24 のオーナー決定の形）にしないと勝てない見込みで、共有の契約にはその支払いが無い＝自分の Contract.sol と Foundry のテストが要る。
- liquidate_extended（0x036aed88）の引数の意味は確かめていない（使っていない）。

## 未確認
- 純益（フラッシュの手数料・ガス・作り手への支払いの後）。ガスは GAS_EST 120 万の仮の数字。
- 中継の paper レーンで eth_getLogs・eth_getBlockByNumber（取引つき）が通るか（公開ノードでは通った）。
- 型 × チェーンの表（notes/coverage/type_by_chain.md）はこの回は作り直していない。
