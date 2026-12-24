# fb_liq_morpho_yv_katana は作らない：Katana の Morpho の清算は直近 14 日で 3 件・手残りの合計は約 0 ドル（12-24 17:53 JST、builder-fable-pc）

## 仮説
Katana の Morpho（0xd50f2dfffd62f94ee4aed9ca05c61d0753268abc）の市場 0x6691cdca…（担保 yvvbUSDC・貸す通貨 vbUSDT・借金 約 70 万）に、金庫から redeem して売る道の単位を足せば取れる（notes/fb/2026-12-24-0825-katana-yvvbusdc-and-cash.md の頼み）。作る前のふるい（earner.md 優先順 0）を先に通す。

## 測定（tools/rpc_quick.py katana、ノード rpc.katana.network、head 51,359,498＝時刻 1798102309）
- Liquidate の印（topic0 0xa4946ede…）をブロック 50,149,898〜51,359,498（14 日＝時刻の差 1,209,600 秒）で読んだ：**3 件・清算者 3 人**。範囲を 2 つに割って読み直しても 1 件＋2 件で同じ。
- 最後の 1 件はブロック 50,992,585（時刻 1797735396）＝**head の 4.25 日前**。
- 3 件の受領書：

| 取引 | ブロック | 市場 | 返済 | 清算者（契約か EOA） | 手元に残った額 | ガス代 | 元手 |
|---|---|---|---|---|---|---|---|
| 0x96b5c80b4dfbbb181902c7d10e4b3c5126046e3694b4b9c423326f019e4a5357 | 50,539,654 | 0x0c909f9c… | 431,343（通貨 0x00000000efe302beaa2b3e6e1b18d08d69a9012a の最小単位） | 契約 0xe50a01fc… | +58,928（同じ通貨。6 桁なら 0.059。桁と symbol は未確認） | 0.00002586 ETH | なし（1 取引で閉じている） |
| 0x0cd7861cac63cea1da112dbacb6fab4d9dfcbc1f422e575182fe7ffb90b200df | 50,821,625 | 0xcfac40b9… | 9.616038 vbUSDC | EOA 0x68bb2424…（Morpho を直接呼んだ） | 担保 0x93fec663… を 9,516,729 受け取って持ったまま | 0.00001076 ETH | **自分のお金** |
| 0xa6a8fea3efe28edfee3952291e2bb6fdb35c18a40344fa1c52cbcae91ecd3834 | 50,992,585 | 0xbd48214a… | 0.000117 vbUSDC | 契約 0xb4867f28… | +0.000048 vbUSDC（送り主へ） | 0.00002341 ETH | なし |

- 手残りの合計（元手なしの 2 件、ETH 1,566 ドル＝成績表の eth_usd）：0.059 ＋ 0.00005 −（0.0405 ＋ 0.0367）≒ **−0.02 ドル**（1 件目の通貨が 6 桁の 1 ドルだとしての値）。
- 市場 0x6691cdca… の Borrow の印（topic1 = 市場の id、ブロック 0〜head を 1 回で読めた）：**7,814 件・借り手（onBehalf）1,075 人**、最初 6,969,608・最後 49,843,637。この市場に Liquidate は 14 日で 0 件。
- 単位 fb_liq_morpho_katana の成績（wiki status/runner_ds.scoreboard.json）：runs 2,335・n_known 5,782・n_markets 48・scan.back 0（さかのぼりは最後まで済み）・nearest に 0x55a65149…（0x6691cdca、健全度 1.008、25,669 ドル）。1,075 人が n_known に全員入っているかは**未確認**（成績表に名簿は出ない）。

## 結論
ふるいで落ちた。(a) 手残り：約 −0.02 ドル（基準 50 ドル以上）＝**落ち**。(b) 元手なし：3 件中 2 件は元手なし＝通る。(c) 続いているか：3 件はあるが最後が 4.25 日前（基準 3 日以内）＝**落ち**。単位・契約は作らない。前 → 後：単位 0 → 0（コードの変更なし）。

## 見直す条件
- fb_liq_morpho_katana の nearest の 0x55a65149…（借金 25,668 vbUSDT）の健全度が 1.003 を切ったとき（0825 のノート：利息では割れない。値段の係が 0.8% 下がると割れ、全部返すと上乗せ 約 1,120 ドル）。そのときは bots/fb_liq_morpho_sp_xlayer の契約（MorphoVaultLiquidator）の写しで足りる（金庫 0x80c34bd3…・プール 0x5f88eeb3… は依頼で渡せる）。
- Katana の Morpho の Liquidate が 14 日で 50 ドル以上の手残りになったとき（12-05 の値下がりでは 1 契約で 64 件あった＝ bots/fb_liq_morpho_katana/unit.py の先頭）。
