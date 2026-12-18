# base-0xaa6ed56d：フラッシュの借り手（flash_morpho）

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 15:31 JST 版の flash_borrowers、受領書は RPC scout-20261218-1630-flash-base-rest1（答え 2026-12-18 15:48:30 JST）の erc20_net＝測った値。ETH は同じ答えの tx 0xfaef4dea… の WETH/USDC の売買 43,937.5 USDC／30.1216 WETH＝約 1,459 USDC を仮の換算に使う）

- 台帳（読んだ数字）：借り手 0xaa6ed56d1d0b2f5bd6f1fb13da91e661fa66c11e。flash_morpho で計 39 回・24 時間 20 回。証拠 0x4d16a2fcedb15ac32bd9aa41cddc7e6cef0e2602e7999a160e7c8e591dd71eea
- 受領書（測った値）：ブロック 71895614 成否 1・送り主 0x288c549f… → 宛先 0xaa6ed56d・関数 0x471317db・ガス代 4.09e-6 ETH。
- 何をしているか：WETH→USDC（0xb4cb8009）→WETH（0x8f905f09）の 2 プールの輪。受け取り口 0xc5e23ae9 に WETH +5.499e-5（約 +0.080 ドル）。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負。
- ガス込みの純益：約 +0.074 ドル
- 判定：**まねない（1 回 0.07 ドル。送り主 0x288c549f は 0x697f38e9 も動かす同じ運用者で、利益の送り先 0xc5e23ae9 は台帳の base-0xc5e23ae9＝既に まねない）**
