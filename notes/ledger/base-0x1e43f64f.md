# base-0x1e43f64f：フラッシュの借り手（flash_morpho）

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 15:31 JST 版の flash_borrowers、受領書は RPC scout-20261218-1630-flash-base-rest1（答え 2026-12-18 15:48:30 JST）の erc20_net＝測った値。ETH は同じ答えの tx 0xfaef4dea… の WETH/USDC の売買 43,937.5 USDC／30.1216 WETH＝約 1,459 USDC を仮の換算に使う）

- 台帳（読んだ数字）：借り手 0x1e43f64f1dfd3ef499ee5cd7fcde82b7314217d1。flash_morpho で計 32 回・24 時間 21 回。証拠 0x6515cec51b948b23ece022a771a0b45af2abb599f369edac00be5ea16f3c6323
- 受領書（測った値）：ブロック 71907347 成否 1・送り主 0x62b91edd… → 宛先 0x1e43f64f・関数 0xdd5cd22d・ガス代 1.30e-5 ETH。
- 何をしているか：借り手が WETH -3.40e-3 を払い、プール 0x37428b02 から 0x37b44b8a を 37,027 出させる（受け手は erc20_net に出ない＝燃やすか 0 番地）。受け取り口 0x25ea0e67 に WETH +2.40e-5。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負。
- ガス込みの純益：借り手から見ると約 −4.9 ドル（輪として閉じていない）
- 判定：**まねない（片側の買い＋燃やす形。利益の形が読めない）**
