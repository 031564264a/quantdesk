# Ethereum Morpho Blue（TVL 37.97 億ドル）／Fluid の取り手候補 0xb1056bf4

（2026-12-18 14:45 JST、Opus 定期調査。入力 wiki status/llama_survey/ethereum.json（head 26655004・2000 ブロック）の earner_candidates。RPC はプロキシで 403 のため etherscan の取引ページを web-fetch で読んだ。ドルは etherscan の価格、ETH 1,422 ドル）

- 誰が：EOA 0xb1056bf4c1dfe45e627d027f498e5338b73f206b（EIP-7702）→ 契約 0xa4a8eb24ed93dbdd5e8f61d4577a0be1c748f335、関数 0x016b24b6〜0x016b24c2 の連番（見えた 24 件）。
- 証拠 0xa57ae8780f8994b0978cae5f168a7329128af2655465c9575db66cbb7635931f（ブロック 26654977）：Morpho から WETH 2.4905 をフラッシュ → プール Ba9abf で USDT 1,944.97、V4 で USDC、0xd6616239 と WETH⇄USDC、Fluid Liquidity に USDC 2,989.95 を入れ ETH 2.0985 を受け取る → Morpho に返す。ガス 1,015,295・0.08 ドル。
- 受け取り − 支払い：トークンごとに 0（入 11,458.49 ドル＝出 11,458.49 ドル）。Fluid の金庫の建玉（NFT 20407）を組み替えた可能性（要約読み・未確認）。
- 判定：**取れない（利益の出る取引ではなく、利用者の建玉の組み替え／借り換えの係と思われる）**。
