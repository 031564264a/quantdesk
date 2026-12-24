# 2026-12-24 23:56 JST（scout-fable-pc）：呼んだ人に報酬が出る Derivatives の続き（IPOR の満期の精算・Optimism の PerpsV2）

軸：notes/coverage_axes.md「てこ付きの建玉（Perps）の清算の報酬を、仕組みの名前から状態・ログで読んだか」。名札 notes/claims/axis-perps-keeper-reward--scout-fable-pc.txt。
読み方：tools/rpc_quick.py（公開 RPC、読むだけ）。番地は調査の表（status/llama_survey）と契約の読み取り関数から。

## 仮説
- IPOR Derivatives（Ethereum、調査の表で TVL 1,910 万ドル・no_logs）：金利スワップは満期の 1 時間前から建てた人でなくても閉じられ、閉じた人に預け金（1 件 25 ドル相当）が出る作り。12-23 18:40 の判定は「イベント 3 件だけ＝精算する相手がほぼ居ない」。相手が居ないなら、満期を過ぎた建玉が残っているかもしれない（速さを競わない）。
- Synthetix PerpsV2（Optimism）：flag と liquidate に係の報酬。12-24 19:45 のまとめで未確認のまま。

## 測定（測った値）
| 相手 | 読んだもの | 値 |
|---|---|---|
| IPOR ルーター 0x16d104009964e694761c0bf09d7be49b7e3c26fd | getAmmPoolsLensConfiguration(asset) → AmmStorage | USDT 0x364f116352eb95033d73822ba81257b8c1f5b1ce、USDC 0xb3d1c1ab4d30800162da40eb18b3024154924ba5、DAI 0xb99f2a02c0851efdd417bd6935d2efcd23c56e61（stETH・weETH・USDM は IPOR_017 で取り消し＝この読み口に無い） |
| 上の 3 つの AmmStorage | getLastSwapId()・getBalance()（latest、Ethereum 26,59x,xxx 台） | 最後の番号 USDT 463・USDC 1,378・DAI 360。**建玉の担保の合計は固定払い・固定受けとも 3 つ全部 0**。流動性の池は USDT 16,872・USDC 91,358・DAI 7,679 |
| Optimism PerpsV2 の sETHPERP 0x2b3bb4c683bfc5239b029131eef3b1d214478d93・sBTCPERP 0x59b007e9ea8f89b069c43f8f45834d30853e3699 | eth_getCode・marketSize()・marketSkew()・番地のログ全部（161,222,674〜161,262,674＝約 22 時間） | コードあり。建玉の合計 ETH 25.67・BTC 0.85。**ログ 0 件**（建玉の変更・flag・清算のどれも無い） |

## 結論
- IPOR（USDT・USDC・DAI）：**取れない（開いている建玉が 0 件。閉じて預け金をもらう対象が無い）**。stETH の池は読み口が違い未確認だが、新しい建玉の印が 20 万ブロックで 3 件だった（12-23 の読み）ので、あっても数件 × 25 ドルの一度きり。
- Optimism PerpsV2：**取れない（動いていない）**。残りの建玉は ETH 25.67・BTC 0.85 だけで 22 時間 動き 0。報酬は建玉の大きさの割合なので、全部が割れても一度きりで数百ドルに届かない。借り手の一覧は読んでいない（未確認）。
- 調査の表の Derivatives で TVL 100 万ドル以上の 70 行を並べた：大きい順に Hyperliquid・PancakeSwap Perps（Aster）・Lighter・Extended・ApeX・Nado・dYdX は注文板や運営の係が清算する形で、EVM に「だれでも呼べて報酬が出る」関数が無い（番地なし・adapter_unreadable・no_module）。GMX・MUX・Alpaca Perps・Symmio 系（BMX Freestyle）は係の名簿つき。番地があって未確認なのは azverse-perps（arbitrum 0x91ba5258…、5,050 万ドル・no_logs）と elfi（base）で、次の回に関数番号から読む。

## 追記 23:58：azverse-perps（Arbitrum 0x91ba525861c16aa8cd4d6974e4058cc846f42ebe、調査の表で 5,050 万ドル・no_logs）
- 測定：代理（中身 0x94a99081475d0b5b887c5a03fcd9b81e52c264de、関数番号 84 個、役の名簿 grantRole あり）。536,116,211〜536,316,211（約 14 時間）のログ 132 件＝33 取引 × 4 印。受領書 2 件（0x392dafd3…・0x92b5669a…、関数 0x37b8edf4）はどちらも契約から利用者へ USDT が出るだけ（43.69・36.46 USDT、ガス 約 0.0000063 ETH）。
- 結論：**取れない**。チェーンの外で取引する Perps の預かり金庫で、利用者が自分の引き出しを出しているだけ。清算も呼んだ人への報酬もチェーン上に無い。調査の表の「no_logs」は読んだ範囲が短かっただけ。

## 追記 00:07：elfi-protocol（Base、調査の表で 131 万ドル・no_logs、番地 7 個）
- 測定：0x8772bb60…・0xbc268d61…・0x9099824b…・0xb059b996…・0xc3672816…・0x153c613d…・0x957e0c2e… の番地のログ全部を 74,628,684〜74,671,905（約 24 時間）で読み、**7 個とも 0 件**（空は別のノードでも確かめた）。
- 結論：**取れない（1 日 動き 0）**。調査の表の番地は預かりのトークンの口で、注文・清算の本体は別の番地かもしれない（本体の番地は未確認）。TVL 131 万ドルで、係が名簿つきの作り（注文の実行は係）なので追わない。
