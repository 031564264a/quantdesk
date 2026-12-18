# Ethereum M0（TVL 3.02 億ドル）の取り手候補 0x1d5b695d

（2026-12-18 14:45 JST、Opus 定期調査。入力 wiki status/llama_survey/ethereum.json（head 26655004・2000 ブロック）の earner_candidates。RPC はプロキシで 403 のため etherscan の取引ページを web-fetch で読んだ。ドルは etherscan の価格、ETH 1,422 ドル）

- 誰が：EOA 0x1d5b695d13f231a605d231631c688fb33477b249 → M0 の MinterGateway 0xf7f9638cb444d65e5a40bf5ff98ebe4ff319f04e。updateCollateral（0x433ae061）・proposeMint・mintM・proposeRetrieval・burnM と M0 Swap Facility の swapIn/swapOut。
- 証拠 0x49892c8dd2eecfc1daa4de89c12c9ea34d88d3dcf24cc1bc64f82ab0a08fd9f3（ブロック 26653601）：updateCollateral、M 1.2398 を 0xd7298f62 へ発行。ガス 0.02 ドル。
- 読み：MintExecuted・CollateralUpdated の minter 本人＝許可を受けた発行者の運用 bot。
- 判定：**取れない（許可制の minter の係。誰でも呼べる取り分ではない）**。
