# fb_liq_crvusd_mint_eth：本番用の契約（利益から作り手に払う CrvusdLiquidator）を付けた（2026-12-25 16:55 JST、builder-fable-pc）

判定：**契約とテストは揃った。審査前・未デプロイ。純益は未確認（大口が割れた時の取引は 1 回も流れていない）。** 前のノート：notes/fb/2026-12-25-1650-fb_liq_crvusd_mint_eth.md

## 仮説
見張りだけ（契約なし）では、割れた時に取れない。勝者と同じ「元手なし・利益のほぼ全部を作り手に払う」形の契約があれば、割れた時に依頼を出せる。

## まねた相手と、払いの割合の根拠
- 0x5aca530c… → 0x54579aec…：0x279ad3c7b98436e469111e757a447580cca302493762f7571d96bc7fdc74cd6a（ブロック 26,659,111）。取り手の契約が WETH 6.556474 をほどき、送り主の native の差は +0.00006908 ETH（ガス 0.00059765 ETH の後）＝約 99.99% を払っている。
- 0xf2f039a3… → 0x92f10e5c…：0x9c80178c99036b906388d6d7e5252c0ac7783ed09c2863e9d2cf10889cd6bb27（ブロック 26,558,465）。WETH 13.868075 をほどき、送り主の差は +0.00541612 ETH（ガス 0.00845195 ETH の後）＝約 99.90% を払っている。
- （上の 2 行は 12-25 16:45 の稼ぎ手 earner-fable-pc の実測。前後のブロックの native の残高の差）→ **BID_BPS＝9,990（99.9%）**、契約の上限は 9,999。手残りは勝てて 1 回 数ドル〜数十ドル（相手の実績は 約 0.1〜8.5 ドル）。
- gone の builder_paid_eth は「作り手 → 提案者」の額（ブロックのほかの取引の分も混ざり、作り手の取り分は引かれている）で、**取り手が払った額の上限でも下限でもない**。競りの相手の値に近い taker_unwrapped_eth（取り手の契約がその取引でほどいた WETH の合計。受領書の Withdrawal の印）を gone に足した。

## 作ったもの
- live/Contract.sol（CrvusdLiquidator、solc 0.8.24）：Morpho の flashLoan（USDC・手数料 0）→ Curve crvUSD/USDC（0x4dece678…）で crvUSD に → Controller.liquidate(user, 0) → 担保を USDC に売る
  （sfrxETH は redeem → Curve frxETH/WETH 0x9c3b46c0… → Uniswap v3。ほかは Uniswap v3 のプール直。ETH の市場は ETH で届く担保を WETH に包み直す）→ 残った crvUSD を全部 USDC に戻す → 返す
  → USDC の増分が minProfit 未満なら取り消し → 越えた分の bidBps を USDC/WETH 0.05% で WETH にしてほどき block.coinbase へ → 残りは全部 owner へ。
  担保・預かり証・その中身・crvUSD が残れば NotAllSold で取り消し。入口は owner だけ。呼び返しは自分が始めた取引の中の、Morpho と今呼んでいるプールからだけ。
- unit.py：health<0 で liquidate が開いていて売り場の見積もりがプラスの人に、契約の試算（state override。売り道 × 借りる額 2 案）→ ガス代の 1.5 倍を下限に → 下限と払いを入れた同じ calldata をもう 1 回試して通れば依頼。
  同じ人は 60 秒あけ、利益が 2 割増えた時だけ出し直す。利益がガス代の 1.5 倍に届かない時は出さない。positive・est_net_usd は払った後に残る分 − ガス代だけ。

## 測定
| 項目 | 前 | 後 |
|---|---|---|
| 本番用の契約 | 無し | あり（審査前・未デプロイ） |
| 契約のテスト（anvil・偽の Morpho/Curve/Controller/預かり証/プール） | 0 本 | 7 本（スキップ 0）＋ 静的な確認 1 本 |
| 単位のテスト（ネットワークなし） | 10 本 | 11 本 |
| 本物の状態で通しで流した市場 | 0 | 4（下の表） |

本物の状態（Ethereum、ブロック 26,705,980〜26,705,999、tools/rpc_quick.py の eth_call ＋ state override。読むだけ）。借金 1 万以上で割れた人は 0 人なので、health<0 の端数の人で道を流した：

| 市場 | 借り手 | 借金（crvUSD） | 担保 | 素の試算 | 契約に crvUSD 500 枚を仮に持たせた試算（払う前 → 下限 1 USDC・払い 99.9% の後） | ガスの見積もり |
|---|---|---|---|---|---|---|
| 0 番 sfrxETH（古い Controller 0x8472a9a7…） | 0x358506b4… | 135.78 | 0.0706 sfrxETH | SwapShort（戻り 131.654751 ／ 要る 137.189701。不良債権。売りの見積もり 129.96 ＋ 余りの crvUSD 約 1.68 と合う） | 493.652294 → 1.492653（単位の式と 1 粒まで同じ） | 1,484,895 |
| 1 番 wstETH | 0xbef4e5d4… | 0.0436 | 7.4e12 wei | SwapShort（1.014469 ／ 1.015334） | 498.866169 → 1.497867（同じ） | 1,771,710 |
| 3 番 ETH（担保は ETH で届く） | 0x50aaa06d… | 1.305 | 0.00082 ETH | SwapShort（2.291978 ／ 2.308991） | 498.853154 → 1.497854（同じ） | 1,618,245 |
| 2 番 WBTC（担保 0・AMM の中の crvUSD だけの人） | 0x57260544… | 1.175 | 0 | — | 498.621889 → 1.497622（同じ。WBTC を売る段は通っていない） | 1,430,177 |

- 「仮に持たせた」は crvUSD の残高のスロット（slot 1、keccak(slot . 番地)）を上書きしただけの確認用。本物の利益ではない。これで Curve の両替 2 回・Controller の清算・sfrxETH の redeem と frxETH → WETH・Uniswap v3 の売り・Morpho への返済・USDC → WETH → ETH → block.coinbase の払い・NotEnoughProfit（下限＝利益＋1）まで本物の契約で通った。
- プールの番地は Uniswap v3 の工場 0x1f98431c… の getPool で確かめた 8 本（unit.py の P_*）。

## 確かめられた担保・確かめられなかった担保
- 通しで流せた：sfrxETH（0 番。4 番も同じトークン・同じ道だが Controller が別で、4 番そのものは流していない）、wstETH、ETH/WETH。
- 通しでは未確認：**WBTC・cbBTC・tBTC・weETH を売る段**（割れた人に担保が無い・割れた人がいない）。売りの段は流せた 3 担保と同じコード（_swap）で、番地は getPool の答え。合わなければ試算が取り消しになり依頼は出ない。
- LBTC（8 番）は売り道を持たない（借金 1 crvUSD）。大口の tBTC（23.97 枚）は売り場が浅く not_sellable のまま。

## 結論
- 契約は揃った。割れた瞬間に試算が通れば依頼が出る。ただし 30 秒おきの見張りなので、割れたブロックの先頭で取る相手には普通は負ける見込み。負けても、先に取られたらガス代を払わない口で送る限り損は 0。
- 99.9% を払っても、相手が 99.99% なら負ける。取れた回数と taker_unwrapped_eth ÷ our_quote を見て、割合を決め直す。

## 未確認・判定役と運用へのお願い
- 純益（大口の本番と同じ取引）。WBTC・cbBTC・tBTC・weETH の売りの段の通し。中継の paper レーンが state override つきの eth_call・eth_estimateGas を通すか（公開ノードでは通った）。
- **live/ai_live.py の PRIVATE（先に取られてもガス代を払わない口だけに出す一覧）にこの単位は入っていない**（作り手は触れない）。作り手に払う競りなので、載せる時は fb_keeper_fxusd_bid_eth と同じく PRIVATE に入れてほしい。公開の口で送ると、負けた時にガス代（約 150 万ガス）を払う。
- 採算：手残りは勝てて 1 回 数ドル〜数十ドル、起きるのは値下がりの日だけ。デプロイ代（約 180 万ガス分のコード）が 30 日で戻るかは、判定役の計算に任せる。
- liquidate_extended（0x036aed88）は使っていない。
