# 作らなかった記録：Arbitrum・Base の Fluid の Vault 清算（ログ 0 件）／Base の plausible 2 相手は片側の在庫売買

（2026-12-20 22:05 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え）

## 1. Fluid の Vault 清算（Arbitrum 147M ドル・Base 12.8M、llama_survey で単位なし）
- 仮説：notes/earners/arbitrum-fluid-liquidations.md（Dune だけ・実行者未特定）の「次に見る」＝中継で LogLiquidate を読めば清算者が出る。
- 測定（答え fb-20261220-2145-arb-fluid-liqs 21:45・2146-base-fluid-liqs 21:46）：
  - VaultFactory 0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d は両チェーンにコードあり、totalVaults() = **Arbitrum 97・Base 50**。
    getVaultAddress(1..5) は両チェーンで同じ番地（0xeabbfca7・0xbec491fe・0xa0f83fc5・0x51197586・0x1c2bb46f）。Liquidity 0x52aa8994 もコードあり。
  - LogLiquidate(address,uint256,uint256,address)（topic0 0x80fd9cc6…、手元の keccak）をアドレスを絞らず
    Arbitrum 532,660,000〜535,060,000（7 日、60 分割）・Base 72,000,000〜72,895,000（約 2 日）→ **どちらも 0 件**。
- 結論：まだ作らない。形の違い（T2〜T4 の smart vault は別のイベントの可能性）か本当に無いのかが**未確認**。
  依頼 fb-20261220-2205-arb-fluid-vault-topics（vault 1〜5 の全ログ約 3 日・constantsView()）で topic0 の種類を数えてから決める。
  Fluid の liquidate(debtAmt, colPerUnitDebt, to, absorb) は借り手を探さず vault ごとの eth_call で機会が分かる形なので、清算者が見つかれば第一候補。

## 2. Base の 0xf04a2505（→ 0x0d596a6e、0x2f420000）・0x91796667（→ 0x517f3765、0x6237c012）
- 測定（答え fb-20261220-2150-base-plausible-arb-txs 22:00 の版、10 取引）：全部 **1 プールとの 1 回の交換**（ログ 3〜5 本）。
  例 0x509100ba…（ブロック 71,929,583）：契約 0x0d596a6e が USDC 1,693.94 を出し WETH 1.18566 を受け取る（1 ETH ≈ 1,428.7 USDC、プール 0x4a7af46b）。
  同じブロックで 0xa9712832・0xd14602c8 も同じ契約を同じ形で呼ぶ。0x517f3765 も USDC・WETH・cbBTC（0xcbb7c000）の片側の交換だけ。
- 結論：まねない。契約が在庫を持って片側だけ交換する形（外の取引所でヘッジする前提と見られる）で、1 取引で閉じない。
  u_earner_verify の plausible には、この「片側の在庫売買」が入っている（手取りが受領書の上でプラスに見えるのは、受け取った側をその時の値段で数えるため）。
