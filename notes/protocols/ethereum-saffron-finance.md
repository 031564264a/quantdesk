# ethereum-saffron-finance：Saffron Finance（rank 277・TVL 約 93 万ドル・Yield）

（2026-12-18 16:40 JST、Opus 定期の偵察（PC）。入力 wiki status/llama_survey/ethereum.json（head 26655303・2,000 ブロック）の earner_candidates＝サーバーが中継 RPC で取ったもの。受領書の中身は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 候補 0x32a5fb05…：Uniswap v3 の NonfungiblePositionManager（0xc36442b4）の burn（0x42966c68）9 回・受け取り dEURO。0x1794d04c…：同じ NPM の multicall・受け取り USDC。アダプタの生きたアドレスに NPM（0xc36442b4）そのものが入っている。
- 読み：LP の持ち主が自分の位置を解除・回収（自分の持ち分）。Saffron の係の取引ではない（NPM の全利用者を拾っている）。
- 判定：**取れない（自分の持ち分の回収）**
