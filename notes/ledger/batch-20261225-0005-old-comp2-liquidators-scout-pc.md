# 古い Compound v2 型・Aave v2 型の市場の清算を受領書で読む（2026-12-25 00:05 JST、scout-pc）

ledger/batch-20261224-1958-tbc-comp2-aave2-scout-pc の「取り手 未確認」の答え。ログはサーバーの答え（依頼 scout-pc-20261224-1955-tbc-comp2-liq-*・…2005-radiantv2-base-liq）、受領書は公開 RPC。

## arbitrum（Hundred・WePiggy）：12-05 03:04 から約 67 万ブロック（読めた範囲の終わりは 530,857,607）
清算 35 件・取引 21 件。3 者。残りは契約に入る受領書の差し引き。

| 契約 | 送り主 | 取引 | 残りの合計 | 1 件の最大 | 判定 |
|---|---|---|---|---|---|
| 0xa8fcef0f8959befccd10060df57e51fad3fb44cc | 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a | 14 | 約 2.8 ドル（ガス 約 0.00065 ETH＝約 1.0 ドルを引く前） | 0.896 USDC.e（0xf5d264729b22d730c2b6b6cfda4d6bb5d72093d2d544f686a89d72b04975d7a4） | まねない（1 件 数セント） |
| 0xbf1d50bf15abcd463cce72a0b8fa1141744f1f9a | 0x4bd355458b34ff51a80f3b21e40cf006f162b355 | 5 | 約 0.94 ドル | 0.764 USDC.e（12 人をまとめて清算、0x14eee671d5ac54ada7295e2ca7adf7ad86338d379f300f9943bf9dbfa98864e1） | まねない |
| 0x48daab9f7ed6e3184c26d9ddaccc356d52d6237f | 0x879c2a2f7e4071ebdc971e508885d4a8cdeaf227 | 2 | 担保の預かり証の端数だけ（別の番地への払いは見ていない） | - | 未確認 |

12-05 の値下がりの日を含めて、全員の合計が約 4 ドル。**直近 14 日の残りは読めた範囲では 0**（読めた範囲は 12-05〜12-07 ごろまで）。fb_liq_comp2_old_arb を作っても期待は 1 回 数セント。

## aurora（Aurigami・Bastion）：12-05 07:00 ごろから 12-24 ごろまで
清算 32 件・取引 29 件。大きいのは Bastion の値段の更新つきの清算だけ（earners/2026-12-25-aurora-bastion-pull-price）。
- Aurigami 側（0x7296432419842764f7db278ebd6c341cd1de6fca・0x83d706df8e21c691a36e24423a9a07d8f2972004）は 1 件 0.29〜0.33 USDC.e と 0.01〜0.09 USDt。ガス 約 0.00005 ETH（約 0.07 ドル）を引くと、後者はほぼ 0 かマイナス。

## base Radiant V2（0x30798cfe2cca822321ceed7e6085e633aabc492f）
43 の区間のうち 12 だけ読めた（残りは budget_exhausted）。読めた 66,084,125〜68,484,124 で清算 0 件。残りは**未確認**。

## polygon wefi
公開の道が古いログを断る（"Historical queries outside the latest 128 block"）。**未確認**。

## robinhood LayerBank（0x433e21dc2bf027910b1635653c2eb630bc7dad43）
古いブロックの状態は全部断られ、本体のできたブロックは分からない。直近 20,000 ブロックのログは 115 件（預け 6・借り 6・返済 20・引き出し 20 ほか、清算の印 0）。
