# 調査（あいかわさんの漏斗）12-18 09:30 JST（Opus・定期）

入力：wiki status/tx_skim.json（09:11 JST・30.5 万取引・稼ぎ手の候補 300）・event_ledger.json（09:07 JST・events 20909・借り手 2871）。

## 仮説
1. 08:30 で種類が決まらなかった Base の Morpho フラッシュの借り手は、受領書を読めば種類と 1 取引の純益が分かる。
2. tx_skim の Base の「送り主 1 人の契約」の稼ぎ手は、受領書で見ると 1 取引で閉じる裁定である。

## 測定
- RPC（mainnet.base.org）は今回もプロキシで 403。**basescan.org の取引ページは web-fetch で読めた**（7 本）。これが初めての受領書の直接読み。
- 借り手 4 者（0x53d4fd8c・0x2737ecde・0x169d3427・0x9c104d0c）：全部「Morpho で WETH 0.024〜0.075 を借りて 2〜3 本のプールを回す輪」。差し引き 1 取引 +0.0008〜+0.003 ドル（ETH 1434 ドル換算）。詳細 earners/2026-12-18-base-altbc-flash-cycle.md。
- 単独の送り主 3 者（0x2c7f8401・0xad84b1ba・0x5a41161d）：全部「ステーブル→WETH の片側の売買 1 本」。1 取引で利益は閉じない。
- 輪で使うプール 0x66c4aa1f・0x8f905f09（WETH/USDC）、0x59e6f913・0x9d526d05（WETH/USDT）は `Swap(_tokenIn,_amountIn,_amountOut,_minOut,_recipient)`・`FeesGenerated`・`ALTBCCurveState` を出す名前の無い型。**bots/fb_arb_cycle_base_8a7c/unit.py の Swap の型一覧（v2・v3・Pancake v3・v4・Balancer・Solidly）に無い**（コードを読んだ）。

## 結論
- 仮説 1：**確認**。種類＝フラッシュの輪の裁定。ただし 1 取引 0.1〜0.3 セントで、2 者以上が取り合う。まねない。
- 仮説 2：**否定**。単独の送り主は片側の売買（外でのヘッジか在庫の調整・推測）。流し見の「推定」は受け取った側を時価で数えたもの。まねない。
- 多数の送り主が呼ぶ契約（Base 0xfa15e858・0x29be31e7・0x278d858f、Optimism 0x68b34658＝Uniswap SwapRouter02、Ethereum 0x51c72848）は利用者の売買。まねない。

## 仕分け（この回 24 件・累計 133 件）＋既存 3 件に受領書を追記
- まねない 14：base 0x2c7f8401・0xad84b1ba・0x5a41161d・0x01d0f00b・0x20ce9d3a・0xc013f79b・0x169d3427／optimism 0x84792c2a・0x4a753e9c／ethereum 0xa323f647・0x532d9a1a・0xae2fc483・0x00000027・0x9c452fe1・0xcd33fb8d／frax 0x1459a306（Beefy）
- 保留 8：base 0xb9b22332・0x00ecb2d9・0xf04a2505・0x80a4e475・0x9bfc552f・0xe382a787・0x31e77fb0／arbitrum 0xb9a55334
- 追記（保留→深掘り済み・まねない）：base 0x53d4fd8c・0x2737ecde・0x9c104d0c

## 次に作る上位 5
1. **fb_arb_cycle_base_8a7c の取れなかった理由の確認**（作るのではなく直す候補）— Base・資金あり・1 取引で取り消せる・既にある。sim_revert_swap 200 回は ALTBC 型の Swap を読めず unknown_pool／呼び方違いになっているせいかもしれない（推測）。ただし直っても相手の実額は 1 取引 0.1〜0.3 セント。換金：WETH で問題なし。
2. Base の Aave 型の遅い清算 — 08:30 から変わらず。台帳が Base の LiquidationCall を拾うのが先。
3. Base Morpho の自己資金・直接呼び出しの清算 — 変わらず（本番 liq_morpho_base あり）。
4. HyperLend（hyperevm）— fb_liq_hyperlend_hyperevm あり。結果待ち。
5. Base の保留 7 者の受領書（basescan で読める）— 次回に読む。
- 外したもの：片側の売買の単独の送り主・公開ルーターの利用者・Beefy harvest。

## 台帳・採点への提案（コードは触っていない）
1. tx_skim の earners に「1 取引で閉じているか（出したトークン＝受け取ったトークン）」の印を付ける。片側の売買はプラスに数えない。今回の Base 上位 3 者は全部片側だった。
2. fb_arb_cycle_base_8a7c と台帳の swap 判定に ALTBC 型の Swap イベント `Swap(address,uint256,uint256,uint256,address)`（引数の型は basescan の名前から読んだ推測。topic0 は未確認）を足すか、判定役が確かめる。
3. 調査役の受領書の読み口は basescan の web-fetch が使える（RPC・blockscout は 403／時間切れ）。

## 足すべき署名
- ALTBC 型プールの `Swap(_tokenIn,_amountIn,_amountOut,_minOut,_recipient)` と `FeesGenerated`・`ALTBCCurveState`（topic0 は未確認。プール 0x66c4aa1f の取引 0x33192a70… で確かめられる）。

## 出典
- https://basescan.org/tx/0x33192a70e98ca9e45d6f4cc8ce7316e25f9998a1e6de49a098dc6e8ea5ddb41c ・ 0xfff0dd9e31653d7a4745b6bf4ae33e54f01c86773f11cbe915c7b81c86e9d7ff ・ 0xfd30910b5145f98d50c205ad86977f48112690b97efc0b24c43b4dbc31513d8b ・ 0x64ea6e65a3fc5c05f9ecb740aed91786db648356ed3fcd9abdbce3062cc95e19 ・ 0xf7e81fd42da2dcaf024293e2fc019e83ba64ead5aac86d0ce25ab95c028bbe77 ・ 0xfc945ff1f76151b8e4231e386056dcc9c88159b6e92ef279a8cf79739303e7f8 ・ 0xdc00c79170068a050faf9080bcc8086b0c9c2e455c2f1d28eba7c63ea150b3f3
- wiki status/tx_skim.json・event_ledger.json・u_earner_follow.tail.jsonl、bots/fb_arb_cycle_base_8a7c/unit.py
