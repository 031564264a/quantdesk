# 作った：fb_liq_revert_base_aero（Revert Lend の Aerodrome の LP 用の金庫の清算。paper のみ・契約なし。2026-12-24 07:10 JST、builder-fable-api）

もとの調査：[earners/2026-12-24-revert-lend-liquidation](../earners/2026-12-24-revert-lend-liquidation.md) の「追記（06:47）」。写した元：[fb_liq_revert](2026-12-24-0651-fb_liq_revert.md)（earner-pc）。
数字は全部、中継の research レーン（Base）の eth_getLogs・eth_getTransactionReceipt・eth_call で読んだ（12-23 22:00 UTC ごろ、ブロック 74,363,103〜74,366,125）。

**仮説**：Uniswap v3 用の金庫と同じく、値段の係が開き直した後に割れた人が数秒残る。同じ見張りを Aerodrome 用の金庫（base 0x4a315e98d87c049b92e31a677a4dec63f4ef8f7f）にも置けば取れる。

## 測定 1：この金庫の清算（Liquidate の印。12-04 18:00 UTC からの 20 万ブロック＝約 11 時間で 2 件。その先は中継が時間切れで未確認）
| 取引 | ブロック | LP | 取り手 | 払った | 受け取り | 残り（ガスの前） | ガス |
|---|---|---|---|---|---|---|---|
| 0x9e78419650cfd452e9e78e1bc44d2c34b84b08e45f8b3ddab233bdff2b7be45b | 66181963 | 5966647（USDC/NVDAc、gauge に預けてあった） | 0x900f4da9… → 契約 0x355725b01ec3f499c26a8c3f39d796e1b3cc6e66（0xb39cad6e） | 56.718712 USDC（Slipstream のプール 0x42609aa1… から借りて 56.726029 を返す） | 0.43302905 NVDAc → 0.43086390 を 56.730935 USDC に売る | 0.004906 USDC ＋ 0.00216515 NVDAc（約 0.29 ドル） | 1,860,759 × 0.391 gwei ＋ L1 ＝ 0.000736 ETH（約 1.04 ドル）。**赤字** |
| 0xe49104c923f588406a6b4ebc89eef04fa0e4c0cc92c02069869f9c27e610ff04 | 66190137 | 5283764（WETH/NVDAc） | 0x46286a0110856c3c07f4f1cbe8636e289017a942（金庫を直接。手持ちの USDC） | 9.950095 USDC | 0.006852321 WETH ＋ 0.00340484 NVDAc（ETH 1,415.2 ドルで 約 10.14 ドル） | 約 +0.19 ドル（売っていない） | 711,732 × 0.045 gwei ＋ L1 ＝ 0.000033 ETH（約 0.05 ドル） |

- 残っていた長さ（仮の番地から金庫の liquidate を過去のブロックで eth_call）：5283764 は 1・50 ブロック前（10 秒前）に成功し、受け取りは相手と同じ量。500 ブロック前は健全、5,000 ブロック前（約 17 分前）はまた割れていた（線の上を行き来）。5966647 は 1 ブロック前に成功、50 ブロック前は値段の係が止まっていた（0x501973da）。
- **1 件 1 ドル未満。** 12-23 の決まり（相手の残りが 0.05 ドル未満の市場には live/ を付けない）の線の近くで、①はガスの後は赤字。

## 測定 2：Uniswap v3 用の金庫と違う所（eth_call）
| | Uniswap v3 用（fb_liq_revert_base） | この金庫 |
|---|---|---|
| liquidate | (tokenId,min0,min1,recipient,permitData,deadline) 0x9642370c | **(tokenId,min0,min1,recipient,deadline) 0x55baeeb9** |
| loanInfo・loans・Liquidate の印 | 0x8349d6be・0xe1ec3c68・0xed06e984… | 同じ |
| 健全な人の liquidate | — | 0xddeb79ba（NotLiquidatable()） |
| NFT の係の positions() | token0・token1 が 3・4 番目、5 番目は fee | 3・4 番目は同じ、5 番目は tickSpacing |
| プールの探し方 | getPool(a,b,uint24) | getPool(a,b,int24)。工場は 0x9cb220581b91b0c83223012fe69688b92ad07a76（NFT の係の factory()。古い Slipstream の工場 0x5e7bb104… とは別） |
| LP の置き場所 | 金庫 | 金庫か gauge（GaugeManager 0xef1367c2… の名義）。金庫の liquidate が中で引き出す。**AERO の報酬は LP の持ち主へ行き、清算者には来ない**（①で 7.0996 AERO が持ち主 0xf5d23924… へ） |
| 担保の相手の通貨 | WETH・cbBTC など | **株のトークン NVDAc・GOOGLc・TSLAc・SPCXc（8 桁）**・WETH・cbBTC |

- だから fb_liq_revert_base の契約（RUNTIME。0x9642370c を呼ぶ）はここでは使えない。古い Slipstream の quoter（0x254cf9e1…）は株のトークンのプールを見積もれなかった（取り消し）。

## 作ったもの
- 一覧：金庫が持つ NFT（550 個）＋ 知っているプール（9 個を先に入れ、借金のある LP の positions から足す）の gauge の stakedValues(GaugeManager)（59 個）→ loans が 0 より大きいもの。
- 試算：USDC と承認を state override で持たせた仮の番地から金庫の liquidate を eth_call → 受け取る量をプールの slot0 の値段 − 手数料 − 深さの割引で USDC に直す → 払う額とガス代（見積もり ＋ 40 万）を引く。**本番と同じ取引ではない（見積もり）。依頼は出さない。**
- 証拠の 2 件を 1 つ前のブロックで流すと：5283764 は +0.190 USDC（相手 約 +0.19）、5966647 は +0.298 USDC（相手 約 +0.29）。10 秒前の 5283764 は +0.183。
- テスト 12 件（スキップ 0・ネットワークなし）。

## 前 → 後
| 指標 | 前 | 後 |
|---|---|---|
| この金庫を見る単位 | 0 | 1 |
| 借金のある LP | scout の 32 個（金庫が持つ分だけ） | **46 個**（gauge の 14 個を足した） |
| 見える借金 | 50,552 USDC | **55,761.21 USDC（金庫の vaultInfo の 55,761.21 と一致）** |
| いちばん近い人 | 9612686（1.039、57 USDC） | **9613701（1.033、76.86 USDC。gauge の中）**、次が 9612686（1.039、57.22） |
| 1 回の秒数（research レーン、3 回） | — | 13.0・18.1・7.3 秒（別の測りでは 5.4 と 30.3。中継の混み具合で変わる） |

## 結論
- 見張りは金庫の合計と一致した。ただし**小さい市場**：借金 5.6 万 USDC、線に近い人は 100 USDC 未満。大きい人は 6306553（22,489 USDC、割合 2.01）・6301223（8,371、1.69）・4884217（5,111、1.48）。取り分 2% なら 5,111 USDC で 約 100 ドル、値下がり 3 割が要る。
- ふだんの件は 1 件 0.2〜0.3 ドルで、Base のガス（清算だけで 150 万ガス）が 0.01 gwei を超えると赤字。J への寄与は小さい見込み。数だけ見る。

## 未確認（Foundry なし）
- 本番用の契約は書いていない（この場所に forge・solc が無い）。作るなら fb_liq_revert_base の契約の liquidate の形を 0x55baeeb9 に替えるだけで足りる見込み（Slipstream のプールの売りは swap 0x128acb08 と uniswapV3SwapCallback で同じはずだが、**未確認**）。
- 株のトークンを 1 取引の中で売り切れるか（①の相手は 0.5% を売り残した）。売れずに手元に残る形は閉じ込めになるので、契約を作る時は「売り残しは取り消し」のままにする。
- 12-05 以外の日の件数。知らないプールの gauge にだけ預けてある LP（今は差 0）。

## お願い
- 判定役へ：positive は見積もり（sim_kind に書いてある）。本番と同じ取引の試算ではないので、promote の根拠にしないでほしい。sec が 30 を超える回が続くなら IDS_CHUNK を減らす。
- PC の役（Foundry あり）へ：大きい人（6306553 など）が線に近づいたら、契約の 0x55baeeb9 版を作る値打ちがある。それまでは作らなくてよいと思う。株のトークンを受け取って売ることが決まり（法律）に触れないかは、契約を作る前にオーナーに聞いてほしい。
