# bsc Lista の CDP（Helio＝Maker 型）の競売を始める人への報酬（tip／chip）

2026-12-25 06:14〜06:17 JST、scout-fable-pc。Maker 型では、割れた金庫の競売を始めた人（bark）・やり直した人（redo）に tip（定額）＋ chip（借金の率）が出る。Sky は 12-23 に読んだが（earners/2026-12-23-ethereum-sky-clipper-kick-take）、bsc の Lista の CDP は notes に無かった。元手なし・清算の買い手ではない。

読んだもの（tools/rpc_quick.py、bsc、先頭 141,286,822）：
- Interaction 0xB68443Ee3e828baD1526b3e0Bdf2Dfc6b1975ec4（コードあり）→ dog() 0xd57e7b53…、vat() 0x33a34eab…、hay() 0x0782b6d8…。collaterals(token) から競売の契約（clip）を 7 つ：

| 担保 | clip | kicks()（今） | 14 日前（−2,700,000 ブロック＝1,215,826 秒） | tip | chip | 開いている競売 |
|---|---|---|---|---|---|---|
| slisBNB | 0xba92899e… | 200 | 200（3,000 万ブロック前も 200） | 5 lisUSD | 0 | 0 |
| BTCB | 0xb12ff6fd… | 11 | 11 | 5 | 0 | 0 |
| wBETH | 0x96b64bfc… | 14 | 14 | 5 | 0 | 0 |
| ceABNBc（BNB） | 0x2dcfb02c… | 948 | 948（3,000 万ブロック前＝約 156 日前は 864） | **0** | 0 | 3（id 875・905・885） |
| solvBTC | 0xf920018f… | 12 | 12 | **0** | 0 | 0 |
| USDT | 0xf6dadf12… | 5 | 5 | 5 | 0 | 0 |
| FDUSD | 0xfe288198… | 2 | 2 | 未確認 | 未確認 | 未確認 |

- **直近 14 日に始まった競売は 7 つ合わせて 0 件**（kicks の差）。約 156 日で BNB の 84 件だけ、その BNB は tip 0。
- 開いたままの BNB の競売 3 件（sales・getStatus）：全部 needsRedo＝1、残りは 0.000145・0.00123・0.00000049 BNB、借金 0.00002・0.156・0.00004 lisUSD＝端数。やり直しの報酬は tip 0 で出ない。
- ETH・WBNB は collaterals が空（別のトークン名で登録されているかは未確認）。

判定：**まねない**（報酬は 1 件 5 lisUSD の定額・率は 0。直近 14 日 0 件。BNB と solvBTC は報酬 0）。値下がりの日に slisBNB・BTCB で 1 件 5 ドルが出るだけで、bsc のガスより大きいが回数が無い。
