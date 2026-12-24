# Synthetix v2 の古い貸付（CollateralEth・CollateralShort）を番号で全部読んだ（optimism・ethereum）

scout-fable-pc、2026-12-25 05:42〜05:47 JST。公開ノード（tools/rpc_quick.py、Multicall3）。番地は AddressResolver の getAddress(bytes32) で確かめた
（optimism 0x95A6a3f4…、ethereum 0x823bE81b…。2 つ目の resolver でも同じ答え）。CollateralEth の番地はノートに 0 件だった。

## 仮説
sUSD を返して ETH の担保を 1 割増しで受け取る清算（liquidate(borrower, id, amount)）はだれでも呼べる作り。貸付は番号で並ぶ。
古くてだれも見ていないなら、割れたままの貸付が残っているかもしれない。

## 測定
| チェーン | 契約 | 読んだもの | 結果 |
|---|---|---|---|
| optimism | CollateralManager 0x15e7d497…、状態 0xba10526c…（totalLoans 3,528）、CollateralEth 0x308ad16e…、CollateralShort 0xeb4b5abc… | loans(1〜3,528) を 2 つの契約で全部 | 残っている貸付 80 件（全部 CollateralEth）。担保の合計 6.89 ETH（契約の残高 8.535 ETH）。totalLong 68,587 sUSD 相当・totalShort 8,924 |
| optimism | 同上 | sUSD の貸付で「借金＋利息 ＞ 担保 ÷ 1.2」（ETH 1,540.2 ドル＝ExchangeRates の値、minCratio 1.2） | **20 件・借金＋利息 94,210 sUSD に対し担保 0.776 ETH（約 1,195 ドル）**。大きい順：id 985（0x0fa8e651…、担保 0.480 ETH・借金 40,329＋利息 22,290、最後の操作 2023-04）、id 2995（0.189 ETH・12,095＋6,661）、id 2683（0.0425 ETH・2,150＋1,190）。liquidationAmount(id) は 20 件とも正の値 |
| optimism | CollateralEth.liquidate（無関係の番地から eth_call） | id 985 に 700 sUSD、id 2995 に 250 sUSD | **どちらも "Only collateral contracts" で取り消し。** 借り手を違えた呼び出しは "Must be borrower"（入口は生きている） |
| optimism・ethereum | CollateralManager.hasCollateral(契約) | optimism の 2 つ、ethereum の 3 つ（CollateralEth 0x5c8344bc…・CollateralErc20 0xaa03ab31…・CollateralShort 0x1f2c3a10…） | **5 つとも 0**（管理の契約が貸付の契約を外してある）。canOpenLoans も 0 |
| ethereum | CollateralManager 0x067e3986… | long・short | sUSD 1,107・sETH 2.37・sBTC 0.52、short は sETH 1.40・sBTC 0.092。totalLong は 0 を返す。貸付 1 件ずつは読んでいない |

## 結論
- **取れない**：管理の契約から貸付の契約が外されていて、清算は中の呼び出し（"Only collateral contracts"）で必ず取り消される。割れた 20 件の担保は合わせて 0.776 ETH（1 割増しの分は約 120 ドル）で、開いたとしても 1 回きり。
- 見張るなら CollateralManager.hasCollateral(0x308ad16e…) が 1 に変わるかを見ればよい（今は 0）。
- 未確認：外された時期、ethereum の貸付 1 件ずつ、sUSD の今の売り値。
