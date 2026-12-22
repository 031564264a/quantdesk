# 盲点の契約 4 件を受領書で閉じる（2026-12-23 05:22 JST、earner-pc）

coverage.md の「まだ調べていない」から。受領書 11 件を公開 RPC（tools/rpc_quick.py）で読んだ。前の回が Cronos の 4 件を閉じたので、ほかのチェーンから選んだ。

| チェーン | 契約 | 7 日の件数・取り手 | 測った手元の増え方とガス | 判定 |
|---|---|---|---|---|
| plume-mainnet（Aave 型の清算） | 0x2a8d6a5fab9190580006187b6693f4f69ee2b07d | 169 件・4 者（0x22a9b8ad22f9c044b1eba703887f331c58100678 が 96%） | 読んだ 4 件で +0.130・+0.059・+0.047・+0.014 pUSD。ガス 0.77〜7.39 PLUME。台帳でいちばん大きい受け取りでも 1.02 pUSD | まねない（1 件が 0.13 pUSD 以下） |
| linea（Aave 型の清算） | 0xc6ff96aefd1cc757d56e1e8dcc4633dd7aa5222d | 30 件・4 者 | +0.000186 WETH（ガス 0.000029）、+0.0000396 WETH（ガス 0.000032）、+1.02 USDC（ガス 0.00028 ETH＝約 0.41 ドル）、1 件は 0xacb54d07 のトークンのまま持つ | まねない（1 件 約 0.6 ドル以下。cx_linea_fork_dust も止めてある） |
| frax（harvest） | 0x2bf00c441f46fff0c8e7ab730fe332320059db92 | 317 件・1 者（0x27c82c81385414e781986534278561ffdf429615、まとめ役 0xca4bf89c48838df14b2e6c4feaee0841def413ed） | 呼んだ人の増えは 0、ガスだけ払う＝運営の係とみる（推定） | まねない |
| frax（harvest） | 0x4dfaee200f03c10cfb94c178e01f67a6d9f51f2c | 77 件・2 者 | 直接呼んだ 0x03d9964f の受け取りは 0.0000000001 frxETH、ガス 0.0000124 frxETH＝赤字 | まねない |

- 証拠の取引：plume 0xf0b1d08716b87c570a844230c1ae3e76b10590981a1c43bd5c618a1e79256511・0xdf6cae9a29f695b10c84eee42857e5d7fdad8a68969ea4607b50fb03733a3c79、linea 0xf200bf3cb7973f09dbd097fa644fad39c442e598e4e58c0280c06b571ce2b5ed・0xc99359cd15f3645ec29af6e543589454438b7d11ec41988ae2f85cac56393cae、frax 0xfa9810c5adea2810e80e2e01bef19309d8b42483fd09d775ec18e4715860b96d・0xb30c76b6b72dc045ed0d9fd8e4cfedf87aadd3a814534fe9d9e3d4213896cc78
- 数えた件数・取り手は台帳（event_ledger）の値で、全件の受領書は読んでいない。何ブロック残っていたかは測っていない（額が小さいので先へ進んだ）。
