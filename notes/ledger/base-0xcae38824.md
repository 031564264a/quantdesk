# base-0xcae38824：フラッシュの借り手（flash_morpho）

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 15:31 JST 版の flash_borrowers、受領書は RPC scout-20261218-1630-flash-base-rest1（答え 2026-12-18 15:48:30 JST）の erc20_net＝測った値。ETH は同じ答えの tx 0xfaef4dea… の WETH/USDC の売買 43,937.5 USDC／30.1216 WETH＝約 1,459 USDC を仮の換算に使う）

- 台帳（読んだ数字）：借り手 0xcae38824cb5ceee27f14d0ea6cf45f3b2f97024c。flash_morpho で計 31 回・24 時間 14 回。証拠 0xee5ee7ba7bfe5e39bfcf62e2154caaa96674f3f7d3e054b65b442d5530ab6027
- 受領書（測った値）：ブロック 71907619 成否 1・送り主 0x258a492a… → 宛先 0xcae38824・関数 0x3213e6c9・ガス代 5.40e-6 ETH。
- 何をしているか：WETH→0x1c616295→0xb170000a→cbBTC→WETH の 4 プールの輪。受け取り口 0x1861fbc0 に WETH +6.18e-6。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負。
- ガス込みの純益：約 +0.001 ドル
- 判定：**まねない（1 回ほぼ 0）**
