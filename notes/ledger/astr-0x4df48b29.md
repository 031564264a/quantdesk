# astr-0x4df48b29：SiO2 Finance（Astar の Aave v2 型）の清算

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- 送り主 EOA 0x9f5a4be5… → 契約 0x8b9cf4bb…（未検証、関数 0x0c4426eb）。24h に 2 回、同じ者。0x4df48b29 は入力の最初の引数に出てくる（貸し出しプールと推定、未確認）。
- 証拠 0x6513aca2：ArthSwap のプールから WASTR 621.14 を借りて vdWASTR を返済、担保 sWBTC→WBTC 0.00005199 を受け取り、ArthSwap で返し、残り **WASTR 1.792 を送り主側で ASTR に**。ガス代 1.3944 ASTR → **差し引き約 +0.40 ASTR**（数セント）。sWASTR 454.5 が Gnosis Safe 0xa9823e58 に発行（準備金と推定）。
- 元手不要（フラッシュスワップで 1 取引）。換金は ArthSwap（同じ取引で実際に売れている）。
- 判定：**まねない**（Astar に資金なし、1 回数セント）。
