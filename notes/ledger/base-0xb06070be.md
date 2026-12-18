# base-0xb06070be：フラッシュの借り手（flash_morpho）

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 15:31 JST 版の flash_borrowers、受領書は RPC scout-20261218-1630-flash-base-rest1（答え 2026-12-18 15:48:30 JST）の erc20_net＝測った値。ETH は同じ答えの tx 0xfaef4dea… の WETH/USDC の売買 43,937.5 USDC／30.1216 WETH＝約 1,459 USDC を仮の換算に使う）

- 台帳（読んだ数字）：借り手 0xb06070be0796e60879a510af81e98c64d8f7c3f0。flash_morpho で計 31 回・24 時間 2 回。証拠 0xa659d46f991a8f761a045cd114d0bd33d37cc26dcb1ebded13e23de9a58046c4
- 受領書（測った値）：ブロック 71800565 成否 1・送り主 0x34b81598… → 宛先 0xb06070be・関数 0x61aa33fe・ガス代 4.86e-6 ETH。
- 何をしているか：USDC 7.5→WETH→0x2ae3f1ec→0xb170000a→USDC の 4 プールの輪。借り手に USDC +0.0103。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負。
- ガス込みの純益：約 +0.003 ドル
- 判定：**まねない（1 回 1 セント未満）**
