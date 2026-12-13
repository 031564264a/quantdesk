# 稼いでいる主体：Fluid（Instadapp）の Vault 清算（Arbitrum）— 実行者のアドレスは未特定

出典：Dune 公開クエリ 9114249（Atomind Data「Fluid liquidation penalties on Ethereum and Arbitrum, monthly」、2026-11-12 実行、読み取りのみ）。
Fluid の公式ドキュメント（liquidation-swaps、FluidVaultLiquidationResolver）。アドレス別の公開結果（6237837・8307155・8324427）は保存結果が無く読めなかった。

## 手口
- 関数：Vault の `liquidate(uint256 debtAmt_, uint256 colPerUnitDebt_, address to_, bool absorb_)`。
  Fluid は清算を「割引価格の swap」として外に出す（liquidation-swaps）。借入トークンを入れて担保を割引で受け取る。
  周辺の FluidVaultLiquidationResolver に getAllVaultsSwap()・exactInput(tokenIn, tokenOut, inAmt)・getSwapTx(...) がある（callStatic で見積もる前提）。
  → 清算 bot だけでなく DEX アグリゲーターの経路として取られる作り。
- Arbitrum の月別（清算ペナルティ＝取り分の総額／件数）：
  3 月 5 ドル/51、4 月 121/39、5 月 593/165、**6 月 21,337/1,550**、7 月 522/8、8 月 1.5/13、9 月 5,560/110、10 月 171/211。
  平常月は 1 件あたり 1 ドル未満（10 月は平均 0.81 ドル）。取り分は急落の月に集中する。
- ガス代と比べて：Arbitrum のガスは 1 回数セントなので平常月でも件数上はプラスになり得る。ただし gas_only ではなく
  **借入トークンを先に入れる資金が要る**（フラッシュローンで包むなら別の契約が要る）。
- 速さ勝負か：未確認（実行者のアドレスと 1 ブロック内の競合を見られていない）。アグリゲーター経由で一般の swap に食われる作りなので、
  専業の清算 bot 同士の速さより「アグリゲーターの経路に載るか」で決まる可能性が高い。

## 結論：取れない（今は）— 資金が要り、live/limits.yaml（全体 10 ドル・1 回 0.50 ドル）では 1 回の取り分がガス代程度
- 割引 1〜3% と仮定すると、10 ドルの借入トークンで取れるのは 0.1〜0.3 ドル。上限内では成り立たない。
- 勝っている主体（アドレス）が特定できていないので、新しい単位は作らない（objective 22:45 の決まり）。
- 次に見るなら：中継の research レーンで Arbitrum の Fluid Vault の LogLiquidate を数日分読み、実行者（tx.from／to）と 1 件の取り分・
  ブロック内の位置を出す（サーバー側でしかできない。このクラウドセッションからは中継に届かない）。
