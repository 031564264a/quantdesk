# optimism-0x7798aba7：フラッシュの借り手（輪の裁定）

（台帳 event_ledger の flash_borrowers。送り主 0x7798aba7…、RPC 依頼 scout-20261218-0630-flash-optimism）

## RPC で確かめた（12-18 15:50 JST、Opus 定期の偵察・PC。wiki status/rpc_answers/scout-20261218-0630-flash-optimism、答え 2026-12-18 15:31:28 JST）
- 測った：tx 0xd59f268a9bcaa7b71c5c9de0d6576abae663fdd768c4afc86fc2709f0c724550（ブロック 160985813、呼び先 0xf8f14c427485d26d2ec1b36edaeb171e36bd7ec3、0x15479b28、ガス 21371930392 wei）。トークンの出入り：0xf8f14c42：0x42000000 +187351289152
- 判定：**まねない（Optimism のフラッシュの輪（USDC→0xc52d7f23→0x4200…42→WETH→USDC）。契約 0xf8f14c42 に残ったのは WETH 187,351,289,152 wei（約 0.0006 ドル）＝1 回ほぼ 0）**
