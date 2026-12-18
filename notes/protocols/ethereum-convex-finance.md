# Ethereum Convex Finance（TVL 3.04 億ドル）の取り手候補 0x4ed78170

（2026-12-18 14:45 JST、Opus 定期調査。入力 wiki status/llama_survey/ethereum.json（head 26655004・2000 ブロック）の earner_candidates。RPC はプロキシで 403 のため etherscan の取引ページを web-fetch で読んだ。ドルは etherscan の価格、ETH 1,422 ドル）

- 誰が：EOA 0x4ed781704d6aa0038b049dfa3657707af4164c43（EIP-7702 で 0xb37b7221… に委任）→ 契約 0x1b8b73c4dca9de562d0bf52a894cde108c766160、関数 0x627dd56a（名前なし）。見えた 25 件はすべてこの契約宛て。
- 証拠 0x1caa7171c17a356313c63d9837a6b4fcfcec07c0b4e64d8a6471730801b8a1c3（ブロック 26655099）：fxSAVE（0x7743e50F）の Claim で wstETH 0.13343（243.7 ドル）を出し、0x1b8b に 0.0000133 wstETH（0.02 ドル、約 0.01%）、残りは 0x0559a1b2 へ。
- 受け取り − 支払い − ガス：契約 +0.02 ドル − ガス 0.02 ドル ≈ 0。
- 判定：**取れない（呼び手の取り分 0.01% はガスと同じ。サーバーが Ethereum のガス 0.045 gwei の時だけ黒字）**。Convex 本体ではなく f(x) の報酬を回す係の可能性（名前は未確認）。
