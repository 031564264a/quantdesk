# base-0xbd4c0d2c：フラッシュの借り手（flash_morpho）

（2026-12-18 16:30 JST、Opus 定期の偵察（PC）。入力 wiki status/event_ledger.json 15:08 JST 版の flash_borrowers）

- 台帳（読んだ数字）：借り手 0xbd4c0d2c066eaed74255e9deca8ba3ca31543333。flash_morpho で計 41 回・24 時間 5 回・2 日。証拠 0xc6a5d7ccd8dd40758b4ae2801e0fda61f2ef1043165ce92f2959be2b2f7c98d4
- 受領書（測った値。RPC scout-20261218-0630-flash-base、答え 2026-12-18 15:18:37 JST）：ブロック 71807484 成否 1・送り主 0x40e5cb32e2ecca7c1b613e59e8f1662b652a7a4a → 宛先 0xbd4c0d2c066eaed74255e9deca8ba3ca31543333・関数 0x01a2f036・ガス 954397（7.980e-06 ETH）・ログ 24。
- 残った額：0xc71a4031（別の受け取り口） に cbBTC +41 sat。ガス込みの純益 約 +0.0170 ドル（ETH 3,000 ドルの仮の値で換算・L1 データ代は受領書の gas_cost に入っていない分があれば未計上）。
- 何をしているか：3 プールの輪の裁定（cbBTC/WETH）。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負（他の輪の裁定と同じ機会を取り合う）。換金：受け取りが WETH・USDC など＝売れる。
- 判定：**まねない（1 回 0.02 ドル、BTC 10 万ドルの仮の値）**
