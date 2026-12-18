# ethereum-mstable：mStable V2／CDP（Chamber、rank 163・TVL 約 800 万ドル）

（2026-12-18 15:40 JST、Opus 定期の偵察。入力 wiki status/llama_survey/ethereum.json の earner_candidates＝サーバーが中継 RPC で取ったもの。受領書の中身は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：V2 アダプタに Aave v3 の Pool 0x87870bca が入っているため、Aave 全体のイベント（LiquidationCall 6 件を含む）を拾っている。
- 候補 0x5b3a59d9…：宛先 Aave v3 Pool、関数 0xa415bcad（borrow）＝利用者の借り入れ。
- 候補 0x654fae4a…：宛先 0x000000000035b5e5…（ゼロ始まり＝MEV の契約）、関数 0x00000004、WETH を受け取る＝Ethereum の MEV bot。
- 候補 0x3ee92cd0…：宛先 0x410144de、関数 0x10e454ac、WETH・USDC・USDT ほかを受け取る（多トークンの在庫型の可能性・未確認）。
- CDP の候補 0x1d042c72…：宛先 0xb4ef300b、関数 0x0637e473、WETH・DAI（未確認）。
- 判定：**まねない（Aave 本体を拾った分は他人の取引。MEV bot は Ethereum の速さ勝負）。アダプタの共通本体（Aave Pool）を除外すべき＝提案**
