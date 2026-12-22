# 橋・注文の代行と、LP の自動複利（2026-12-22 23:45、scout-pc）

「速さを競わない」見方でまだ閉じていなかった 3 つを、公開 RPC（tools/rpc_quick.py）で直接数えた。**3 つともまねない。**

## 1. Revert Compoundor（Uniswap v3 の LP の自動複利）
- 仮説（12-17 から未確定）：`autoCompound` は誰でも呼べて、呼んだ人に報酬が出る。運営が廃止と書いているので放置されているはず。
- 測定：契約 0x5411894842e610c4d0f6ed4c232da689400f94a1 が今も持つ LP は Ethereum 108・Arbitrum 563・Optimism 701・Polygon 1,299（NPM の balanceOf）。流動性が残るのは 23・117・438・225。
  全部を eth_call で試すと 643 件が成功し、入れ直せる手数料は合わせて 約 658 ドル（204・69・325・59、値段は Uniswap v3 の slot0 から自分で計算）。
- 結論：**報酬は 0**。`compounderRewardX64()` が 4 チェーンとも 0（`totalRewardX64()` は 2% のまま＝全部が運営の取り分）。報酬の受け取り方（NONE・TOKEN_0・TOKEN_1）を変えても reward0・reward1 は 0。放置されているのは、呼ぶ人に何も出ないから。閉じる。

## 2. Across の橋の代行（relayer）
- 測定：Base・Arbitrum・Optimism・Polygon の SpokePool の 24 時間のログ。支払い（FilledRelay）3,647 件・預け入れ（FundsDeposited）4,441 件。4 チェーンの間で、同じ通貨（USDC・USDT・WETH）どうしで突き合わせできた 661 件を数えた。
  - 預け入れから支払いまで：中央値 0.3 秒、9 割が 13 秒以内。**60 秒以上残ったのは 1 件**（手数料 0.11 ドル）。
  - 手数料（入れた額 − 渡した額、ガス前）：661 件で 27.0 ドル。上位の 0x07ae8551 が 412 件で 12.3 ドル。30 ドル以下の 450 件は合わせて 1.1 ドル。
- 数えていないもの：Ethereum など 4 チェーンの外との行き来（残りの約 3,000 件）、通貨が変わる注文。Arbitrum の時刻は 7,200 ブロックごとの時刻からの補間（誤差は数秒）。
- 結論：まねない。渡すお金を先に出す（元手が要る・1 取引で取り消せない）、数秒の速さ勝負、額も小さい。

## 3. UniswapX の注文の代行（filler）
- 測定（24 時間の Fill）：Arbitrum 168 件・8 者、Ethereum 1,159 件、Base は読んだ契約で 0 件（契約の番地が今のものかは未確認）、Unichain は公開ノードが古いブロックを断り未測定。
- 1 取引で完結し元手の要らない相手は Ethereum の 0x41dee1855293e4450cd67459047f372d4d818143（送り主 0x500230…）：13 件の受領書で、値段の分かる通貨の残り 3.44 ドル、ガス 3.39 ドル＝**ほぼ 0**。残り 8 件は値段の分からないトークンが少し残るだけ（換金は未確認）。
- 流し見の「深掘り候補」で一番上だった 0x1fb443c3 → 0x06fd4eb2（3,397 ドル）は、USDT・USDC と WBTC を持ち高で交換する在庫の売買（例 0x6b01c47e…：+2,143 USDT・−0.0471 WBTC）。0x7af71a52 も WETH と別の通貨を交換する在庫型。**読んだ数字の 3,397 ドルは利益ではない。**
- 結論：まねない。注文は取引の前に公開されず業者の口から届き、値段が下がる競売の損得の境目で取られる。

証拠の取引：0x69a30b1066463af6324f521e5f88f5fdbe8fa39c5f24fdf0a3f5bb55f0fdd564（+1.459 USDT・ガス 0.41 ドル）、0x6b01c47e8e94807487e2b34f1c735d976366bd4d0ce0dbb979ddacc6c802abab（在庫の売買）、0x45eedf1a3c6caf9845e4abed4be5db76e241be9a789cab64a3536784dd2157c2（Across で 60 秒を超えた 1 件）

## Superfluid（流れの清算）
- CFA の契約の FlowUpdated を約 1 日（40,000 ブロック。Base は 43,000）数えると、Polygon 0・Optimism 1・Arbitrum 0・Gnosis 3・Celo 0・Base 11 件。流れの清算（AgreementLiquidatedV2）は、Polygon・Optimism・Arbitrum・Gnosis・Avalanche・Celo で 0 件、Base は流れを止めた取引 6 件の中に 0 件。BSC は範囲を断られて未確認。小さすぎるので閉じる。
