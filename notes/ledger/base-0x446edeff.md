# base-0x446edeff：フラッシュの借り手（flash_morpho）

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 15:31 JST 版の flash_borrowers、受領書は RPC scout-20261218-1630-flash-base-rest1（答え 2026-12-18 15:48:30 JST）の erc20_net＝測った値。ETH は同じ答えの tx 0xfaef4dea… の WETH/USDC の売買 43,937.5 USDC／30.1216 WETH＝約 1,459 USDC を仮の換算に使う）

- 台帳（読んだ数字）：借り手 0x446edefff67d0c6dc0f8b66e6e04a72f58ed5565。flash_morpho で計 38 回・24 時間 4 回。証拠 0xdb8da9cf2eb1301c12a83cd58c49cbee77d7904757b3cddd3ec7b10569b1df9b
- 受領書（測った値）：ブロック 71789943 成否 1・送り主 0x8c9beb5a… → 宛先 0x446edeff・関数 0x81770b00・ガス代 3.48e-6 ETH。
- 何をしているか：WETH⇄cbBTC（0x5520385b・0xec3c3755）の 2 プール。借り手自身に WETH +6.41e-6（約 +0.009 ドル）。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負。
- ガス込みの純益：約 +0.004 ドル
- 判定：**まねない（1 回 1 セント未満）**
