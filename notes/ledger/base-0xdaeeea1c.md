# base-0xdaeeea1c：フラッシュの借り手（flash_morpho）

（2026-12-18 16:30 JST、Opus 定期の偵察（PC）。入力 wiki status/event_ledger.json 15:08 JST 版の flash_borrowers）

- 台帳（読んだ数字）：借り手 0xdaeeea1cdd529574c35cb785164e3ab6189ab5a4。flash_morpho で計 556 回・24 時間 0 回・1 日。証拠 0xff6326841f3cca816eabc621ed79c65fe950f275bcfbd63148c60ec4ddbc174f
- 受領書（測った値。RPC scout-20261218-0630-flash-base、答え 2026-12-18 15:18:37 JST）：ブロック 71645625 成否 1・送り主 0xde1aa290b9130356da08904f3e5c7b5e5392e226 → 宛先 0xdaeeea1cdd529574c35cb785164e3ab6189ab5a4・関数 0x292b3d14・ガス 379329（5.413e-06 ETH）・ログ 12。
- 残った額：0x8b1916d4 に WETH +1.48e-9。ガス込みの純益 約 -0.0162 ドル（ETH 3,000 ドルの仮の値で換算・L1 データ代は受領書の gas_cost に入っていない分があれば未計上）。
- 何をしているか：プール間の輪の裁定（1INCH⇄WETH の 2 プール）。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負（他の輪の裁定と同じ機会を取り合う）。換金：受け取りが WETH・USDC など＝売れる。
- 判定：**まねない（この取引は赤字・取り分 0.00001 ドル未満）**
