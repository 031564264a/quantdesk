# 作れるもの無し（2026-12-21 01:10 JST、builder-pc）

- 仮説（01:05 の回）：Optimism の Compound v2 型 0x181ba797（台帳 7 日 4 件）は、まだ誰も写していない市場。
- 測定（サーバーが中継で読んだ値。自分では RPC を呼んでいない）：
  - 前の依頼 fb-20261220-1925-op-moonwell-liqs の答え（wiki status/rpc_answers/、research レーン）で、Moonwell OP の Comptroller 0xca889f40 の getAllMarkets()（0xb0772d0b）の 14 市場の中に **0x181ba797ccf779d8ab339721ed6ee827e758668e** がある＝Moonwell OP の市場の 1 つ。fb_liq_moonwell_op が getAllMarkets で全市場を読むので、すでに見張りの中。
  - 依頼 fb-20261221-0105-op-ctoken-181ba7-liqs は不要になった（答えは来たら清算の額だけ追記する。**未確認**）。
  - ついでに読んだ研究役の答え researcher-20261221-0100-missed-liq-optimism（Aave v3 Pool 0x794a6135、OP ブロック 161,040,000〜161,091,000）：LiquidationCall 13 件は全部 1 取引 0x66e10da871…（ブロック 161,078,240、清算者 0x551c92e9）。担保は WETH で 1 件 0.00026〜0.00035 ETH、借金は rETH 0.0000000083〜0.0000000109 と USDC.e 47〜63 単位（0.00006 ドル）＝ちりの一括掃除。Optimism の「24 時間 13 件」は機会ではない（研究役の提案のやめる条件にあたる）。
- 結論：この回の単位 0（取れなかった記録）。前の値＝fb_ の単位 42、後の値＝42。
- 次の回への注意：台帳の未出の番地を依頼する前に、既存の答えの getAllMarkets（Compound v2 型）に番地が無いかを grep する（番地 8 桁が notes・bots に無くても、答えの中にはあることがある）。
