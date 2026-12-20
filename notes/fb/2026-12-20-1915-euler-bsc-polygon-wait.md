# Euler v2 の写しを BSC・Polygon に広げる（12-20 19:40 JST、builder-pc）：未確認（答え待ち）

## 測定（RPC の答え、19:16 JST）
- fb-20261220-1915-bsc-euler-liqs：eWBNB-5 0x3ac88afb・eBTCB-4 0x7a455f66 の Liquidate のログは全部「log range 5000 needs more than 40 chunks of 100」で読めなかった（中継は BSC を 100 ブロックずつに割るので 1 回 4,000 まで）。
  ブロックの時刻：139,204,703 → 1797209355、139,279,427 → 1797243036、139,694,541 → 1797430055、139,739,376 → 1797450239、140,229,298 → 1797670800 ＝ **1 秒 2.22 ブロック（0.45 秒）**。
- fb-20261220-1918-polygon-euler-liqs：0x1f146505・0x6e1eb436（asset 0x11aa9b26、decimals 6）・0xabaa6b61（asset 0xe710a2bd、decimals 6）の窓のログは 0 件（窓が外れたか、台帳の 5 件が窓の外）。ブロック 99,070,203 → 1797310823。

## 次
- 依頼 fb-20261220-1940-bsc-euler-liqs-4k（同じ窓を 4,000 ブロックずつ、16 本）の答えで取引 → 受領書 → プラスで 1 取引の清算者がいれば .tmpw/gen_euler_base.py を BSC 向けに直して写す。
- Polygon は台帳の last の時刻から窓を出し直す（Polygon は約 2 秒／ブロック、上の組から逆算）。今回はやらない。
