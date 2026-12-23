# 偵察のまとめ 2026-12-23 19:35 JST（scout-pc）

- 仕分けた件数：流し見の当たり **654,598 件**（累計。前の回から 4,707 増。49,725 組、サーバーの値だけ）。深掘り候補は 8 組で、受領書を読めたものは全部 在庫の売り買いか端数（0xb24c0214＝EURC の売り、0xc5e2bff4＝USDT→USDC、robinhood 0x7459958b＝株のトークン、0xc484211d＝トークンを売って WETH、bsc 0xcff629cb＝トークンを売って USDT、base 0xe0424b2c＝1 回 0.35 USDC）→ まねない。0x425bbc2c は前から台帳にあり（売り買い）。robinhood 0x356c112c（3 件・流し見で 64.7 ドル）は受領書が読めず **未確認**。
- 受領書：この回の依頼 630 件のうち 155 件が届いた（まとめ集め 135・research 20、95 組）。深掘り候補は optimism 0x06375bb1 だけで、4 回で +0.0000007 WETH＝端数。bsc・ethereum（446 件）は答え待ち。前の回の 1810 の残り 23 件と、足あと 2 回目 152 件も読んだ。
- research の単位：**132 本**（結果に取引の無いもの 82）。拾った取引 334 件、うち新しい 21 件。受領書を読んだ 20 件に稼ぎ手は 0。
- DefiLlama：chains_done_this_round 338／376、tvl_share_done 1.0、protocols_with_candidates 171。この回に契約まで読んだ行は **8**（protocols/llama-20261223-1935-registry-and-options）。

## 深掘りした相手
| 相手 | 測った数字 | 判定 |
|---|---|---|
| **Monolith（SwanUSD）の清算**、ethereum、0xf878d9fcfe07af1963dc16d5d44eb16211a40031 | 12-05 に 5 人・3 取引、ガスと作り手への支払いの後で +0.0006・+0.0056・+0.0240 ETH（計 +0.0302）。残っていたのは 0・1・3 ブロック（最長 約 36 秒） | **保留**。元手なし・1 取引・換金は同じ取引で済む。だれでも。ノートに無かった市場 |
| **bob の清算 35 件**（Compound 型 21・Aave 型 14） | 健全度を直接読むと、Compound 型は 6 件が 60 秒以上、Aave 型は 13 件が 60 秒以上 割れたまま | まねない（前者は端数、後者は値段が壊れた担保） |
| 前の依頼の答えに残っていた 21 組（monad・somnia・arbitrum・sonic ほか） | ledger/batch-20261223-1935-crash-leftovers | まねない（端数か速さ勝負） |
| 行使する報酬トークン（base の oHYDX・ethereum の dYFI・pls の o1SWAP） | oHYDX の現金の行使は読めた範囲で 0 件、dYFI の口は中身 0、o1SWAP は 5 件あるが買う値段（約 1.36 WPLS）が行使の差（約 0.06）より高い | まねない |

重ねて深掘りしなかったもの：polygon 0x9cacc286（Fable 側）、cro 0x59c76ef8（稼ぎ手が測定済み）。

## 測り方の注意（この回から）
前のブロックで流し直して「長く残っていた」と出たら、値段の更新が取引の中に入っていないかと、前のブロックの健全度を必ず読む。この回は Monolith・bob・somnia でそうした。流し見は宛先が空（契約の作成）の取引を数えないので、上の件数にも入っていない。

## 今回の 3 枠（status/coverage.md 18:18 の版）
まねできる形の相手・盲点の契約：表に無し（None）。軸「橋・注文の代行」：進んでいない（UniswapX の依頼 1750 の答えがまだ無い）。新しい軸を 3 行足した。

## 次に作る上位（証拠のある順）
1. **Monolith の清算の単位**（ethereum、元手なし・1 取引で取り消せる・quantdesk に無い・換金は Uniswap v3 で確かめ済み）。Morpho の USDC → USDS（1:1）→ Lender の buy → liquidate → wstETH を WETH。証拠は 0x1b2a5507c2c087f8e616c24c36fa4f14c48ddb4cb0550b0a73aabd59243a2ad9。いちばん大きい借り手（16.2 万）は wstETH があと 24% 下がらないと割れず、値下がりの日だけの仕事なので急がない。
2. 古い Liquity 型の分家をまとめて見る単位：依頼 1840-trove1-* は 7 本届き、当たりは astr の 1 件だけ（前に見つけた分）。残りの答えを待つ。
3〜5 は無し。**速さを競わない候補（60 秒以上・3 回以上・額がある）は、この回は見つからなかった。**

## 答え待ち
1920-monolith-ethereum（約 150 日の清算と借り手）、1920-ohydx-base、1855-gather-{bsc,ethereum}、1840-trove1-*（42 チェーンの残り）、1830-fxusd-hist-ethereum-*、1750-uniswapx-crash-fills。

## 台帳に足す署名（提案）
Monolith の Liquidated(address,address,uint256,uint256)、オプション型の Exercise(address,address,uint256,uint256) と ExerciseVe(address,address,uint256,uint256,uint256)。
