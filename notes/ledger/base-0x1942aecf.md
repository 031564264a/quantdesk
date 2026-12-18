# base-0x1942aecf：フラッシュの借り手（flash_morpho）

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 15:31 JST 版の flash_borrowers、受領書は RPC scout-20261218-1630-flash-base-rest1（答え 2026-12-18 15:48:30 JST）の erc20_net＝測った値。ETH は同じ答えの tx 0xfaef4dea… の WETH/USDC の売買 43,937.5 USDC／30.1216 WETH＝約 1,459 USDC を仮の換算に使う）

- 台帳（読んだ数字）：借り手 0x1942aecf922630a851c30525257c8fa955e56609。flash_morpho で計 34 回・24 時間 0 回。証拠 0x820af86f29f5ec696f67883f79682842b509a8288dc173448dee671d7e1f81f8
- 受領書（測った値）：ブロック 71804591 成否 1・送り主 0xeb928282… → 宛先 0x1942aecf・関数 0xae524d2c・ガス代 5.89e-6 ETH。
- 何をしているか：WETH 1.5 で 0x24e6e079・0xbdb9300b・cbBTC を回す 3〜4 プールの輪。送り主 0xeb928282 に WETH +1.612e-4（約 +0.235 ドル）。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負。
- ガス込みの純益：約 +0.226 ドル
- 判定：**保留（1 回 0.23 ドルだが 24 時間 0 回＝1 日だけ動いて止まった。0x24e6e079 の正体は未確認）**
