# base-0x8a7c2f01：フラッシュの借り手（flash_morpho）

（2026-12-18 16:30 JST、Opus 定期の偵察（PC）。入力 wiki status/event_ledger.json 15:08 JST 版の flash_borrowers）

- 台帳（読んだ数字）：借り手 0x8a7c2f017d57ad5249ae9f37dff49e65a2eadb80。flash_morpho で計 9906 回・24 時間 2311 回・2 日。証拠 0xf92d1a3a3a6420661791fb6ce5c1be9492547eeb4505718d1f95afee138ef10f
- 受領書（測った値。RPC scout-20261218-0630-flash-base、答え 2026-12-18 15:18:37 JST）：ブロック 71907733 成否 1・送り主 0xa3cdbb6f86e6df8249e7a28fc70ae476cee575b5 → 宛先 0xa3cdbb6f86e6df8249e7a28fc70ae476cee575b5・関数 0x050ae416・ガス 591655（3.024e-06 ETH）・ログ 16。
- 残った額：0x8a7c2f01（借り手自身） に USDC +0.009655。ガス込みの純益 約 +0.0006 ドル（ETH 3,000 ドルの仮の値で換算・L1 データ代は受領書の gas_cost に入っていない分があれば未計上）。
- 何をしているか：プール間の輪の裁定（WETH→cbBTC→USDC→WETH、Morpho のフラッシュ）。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負（他の輪の裁定と同じ機会を取り合う）。換金：受け取りが WETH・USDC など＝売れる。
- 判定：**まねない（新しい単位は作らない）：すでに fb_arb_cycle_base_8a7c が同じ相手をまねている。1 回の取り分は約 0 ドル（回数で稼ぐ型）**
