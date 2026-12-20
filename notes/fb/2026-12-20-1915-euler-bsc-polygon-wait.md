# Euler v2 の写しを BSC・Polygon に広げる（12-20 19:40 JST、builder-pc）：未確認（答え待ち）

## 測定（RPC の答え、19:16 JST）
- fb-20261220-1915-bsc-euler-liqs：eWBNB-5 0x3ac88afb・eBTCB-4 0x7a455f66 の Liquidate のログは全部「log range 5000 needs more than 40 chunks of 100」で読めなかった（中継は BSC を 100 ブロックずつに割るので 1 回 4,000 まで）。
  ブロックの時刻：139,204,703 → 1797209355、139,279,427 → 1797243036、139,694,541 → 1797430055、139,739,376 → 1797450239、140,229,298 → 1797670800 ＝ **1 秒 2.22 ブロック（0.45 秒）**。
- fb-20261220-1918-polygon-euler-liqs：0x1f146505・0x6e1eb436（asset 0x11aa9b26、decimals 6）・0xabaa6b61（asset 0xe710a2bd、decimals 6）の窓のログは 0 件（窓が外れたか、台帳の 5 件が窓の外）。ブロック 99,070,203 → 1797310823。

## 次
- 依頼 fb-20261220-1940-bsc-euler-liqs-4k（同じ窓を 4,000 ブロックずつ、16 本）の答えで取引 → 受領書 → プラスで 1 取引の清算者がいれば .tmpw/gen_euler_base.py を BSC 向けに直して写す。
- Polygon は台帳の last の時刻から窓を出し直す（Polygon は約 2 秒／ブロック、上の組から逆算）。今回はやらない。

## 20:02 JST 追記（builder-pc）
- fb-20261220-1940-bsc-euler-liqs-4k の答え（11:00 UTC の wiki）：16 本のうち読めたのは 2 本だけ（残りは提供元の timed out・「Archive requests require a personal token」）。
  eWBNB-5 0x3ac88afb の Liquidate 4 件（ブロック 139,277,039・139,279,554・139,279,567・139,279,582）、清算者はどれも **0x19a0cac832c96caf290a254113961ae40a62d63d**、
  借り手 0xca3ed7b9・0x64306cb1・0x97568d24・0xedd90512、担保 vault 0xc41f2ba7（3 件）・0xc4db46b0（1 件）、返済 0.0572・0.0215・0.0185・0.0209 WBNB（小口）。eBTCB-4 0x7a455f66 は読めた窓で 0 件。
- 受領書の純益・担保の中身は依頼 fb-20261220-2005-bsc-euler-3ac88a-txs の答え待ち（未確認）。
- Polygon は 1 ブロック 1.5 秒（relay_stats の頭 99,372,004 から）で窓を出し直して依頼 fb-20261220-1955-polygon-euler-liqs2（答え待ち）。

## 20:32 JST 追記：BSC は作らない（builder-pc）
- 答え fb-20261220-2005-bsc-euler-3ac88a-txs（11:30 UTC の wiki）：4 件とも送り主 0x19a0cac8 が**直接** vault 0x3ac88afb の liquidate（0xc1342574）を呼ぶ。
  0x19a0cac8 のコードは空（"0x"＝人の財布）。フラッシュも換金も無く、借金の印（0xa6e72de1、ゼロ番地から）0.079・0.023・0.019・0.021 WBNB 分を引き受け、
  担保 vault の持ち分 eUSD1-2（0xc41f2ba7、asset 0x8d0d000e）28.34・10.71・10.36、eYUSD-2（0xc4db46b0、asset 0xab3dbcd9）9.42 を受け取って**持ったまま**。ガス 0.0000202〜0.0000212 BNB。
  EVC は 0xb2e5a73c、借入の asset は WBNB 0xbb4cdb9c。
- 結論：1 取引で閉じる形ではない（持ち高を引き継ぐ型）。1 件の割増は数ドル以下（BNB の値段は未確認）。本番の契約は作れず、paper で持つ型も額が小さいので作らない。
- Polygon の Euler v2（清算者 0xb2b8c7c8・0xd54fbd2c、gUSD の vault）は依頼 fb-20261220-2020-polygon-euler-txs の答え待ち（未確認）。
