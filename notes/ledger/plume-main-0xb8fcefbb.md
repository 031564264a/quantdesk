# plume-mainnet 0xb8fcefbb1c92ae7b41eee40ebc91c810836fac46（Aave v3 型の Pool。2026-12-24 12:36 JST、scout-fable-pc）

判定：**まねない（割れた借り手は残っているが、通貨が止められていて清算できない）**。

- 見つけ方：調査の表の番地からたどった Aave 型の Pool のうち、値段が全部読めて、番地がノート・bots に無いもの 27 個を借金の額で並べた 1 位（tools/scout_batch_staleoracle_survey.py の表 → 通貨ごとの借金 × 値段）。値段の係 0xe776a6e8e4cc93b66430feed830a0deae6f13a1d。
- 何が起きているか（eth_getLogs・eth_call、公開ノード、先頭 114,357,443）：Borrow と LiquidationCall のログ 65,550 件、借りた人 5,335、清算 592 件（最後は ブロック 106,975,753 と 106,976,095、取引 0xae0363275bd951f3a426b6254efee58af365daaa6a420683734311ced5b15d43・0x6384d422ac6e3b4d12c6858e8bc099eba157d6476e3f63d7453c947abf1ec4c4）。最後の借り入れはブロック 78,604,498。
- いま：借金のある人 3,722、借金の合計 約 56,800 ドル（FBTC 1.0・pUSD 5,997・WPLUME 208,631・USDC.e 1,523）。健全度 1 未満が 852 人（借金 8,825 ドル・担保 5,639 ドル）、担保が 5 ドルを超えるのは 45 人。上位：0x2cacf280…（WETH 0.7914 で USDC.e 1,305 借り、HF 0.74）、0x16121b64…（WETH 0.7598 で pUSD 1,138、HF 0.82）、0x0042c7d5…（WETH 0.5883 で pUSD 895、HF 0.80）、0xb49d3e59…（pUSD 1,398 で pUSD 1,425、HF 0.88）。
- なぜ残っているか：設定（getReserveData の先頭）で USDT・USDC.e・pUSD・WETH・FBTC・USDa・sUSDa が停止（paused）、WPLUME は凍結。Aave v3 は担保か借金の通貨が停止中だと liquidationCall が通らない。pUSD・USDa・sUSDa の値段は固定 1.0（元 0x8a376642… の latestRoundData は取り消し）。USDT・USDC.e・pUSD は現金 0。
- 確かめ：無関係の番地（0x…dEaD）から liquidationCall(WETH, pUSD, 0x16121b64569fb0817b1389f502de7ba5f92ec711, 1 pUSD, false) を eth_call（12:37 JST、rpc.plume.org、latest）→ 取り消し "29"（RESERVE_PAUSED）。
- 換金：確かめていない（清算が通らないので）。WETH の担保 3 人分で 約 2.14 WETH（約 3,270 ドル）、取り分 10% なら一度きりで多くて約 300 ドル。停止が解かれない限り取れない。
- 個人の bot かプロトコルの係か：過去の 592 件の取り手は読んでいない（未確認）。
