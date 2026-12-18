# base-0xf89bf9fd：フラッシュの借り手（flash_morpho）— 1 取引 +15.6 USDC

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 15:31 JST 版の flash_borrowers、受領書は RPC scout-20261218-1630-flash-base-rest1（答え 2026-12-18 15:48:30 JST）の erc20_net＝測った値）

- 台帳（読んだ数字）：借り手 0xf89bf9fd114062feabf0b630f9df336ce00f829e。flash_morpho で計 36 回・24 時間 0 回・活動 1 日（first 1797503546・last 1797549531）。証拠 0xfaef4dea91aaeb93eba41b9d94b6b8f93ba9d29dfa9080b924f8050f914b83db
- 受領書（測った値）：ブロック 71795782 成否 1・送り主 0x4a2b3665… → 宛先 0xf89bf9fd・関数 0xce546896・ガス代 3.63e-5 ETH（約 0.05 ドル）・ログ 35。
  - 0x25a4d820：USDC +43,937.500000（ちょうどの額）・WETH −30.1216
  - 0x5520385b：WETH +30.1216・USDC −43,953.127435
  - 受け取り口 0xe6dd0660：USDC **+15.627435**
- ガス込みの純益：**約 +15.58 ドル（1 回）**。WETH を 1,458.66 USDC で買い 1,459.18 で売った差（0.036%）× 30 WETH。
- 何をしているか：フラッシュで USDC 4.4 万を借り、0x25a4d820（ちょうどの額で約定＝指値・RFQ・TWAMM などの注文の疑い）から WETH を買い、0x5520385b で売る。主体：個人の bot（受け取り口 0xe6dd0660 は Arbitrum の ds_scout の thin-pool backrun の送り主と同じアドレス＝notes/earners/arbitrum-0xe6dd0660.md。複数チェーンで動く運用者）。速さ：速さ勝負。元手：なし（フラッシュ）。換金：USDC で受け取る＝そのまま。
- 判定：**深掘りする（24 時間 0 回で止まっている。0x25a4d820・0x5520385b の正体と、36 回の各回の額を RPC で確かめる：依頼 scout-20261218-1557-deep-base-0xf89bf9fd）**

- 同じ相手の受領書ノート（u_earner_verify が読む）：[earners/base-0xf89bf9fd.md](../earners/base-0xf89bf9fd.md)（整理役 12-18）
