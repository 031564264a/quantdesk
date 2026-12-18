# ethereum-uncx-network-v4：UNCX Network V4（rank 62・TVL 約 6,200 万ドル）

（2026-12-18 15:00 JST、Opus 定期の偵察。入力 wiki status/llama_survey/ethereum.json の earner_candidates＝サーバーが中継 RPC で直近 2,000 ブロックのログと受領書から出したもの。この回は受領書の中身を読めていない＝純益は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：アダプタ 8 件が生きている（ロッカー 0xbd216513 ほか）。ログ Transfer 393・受領書 20。
- 候補 0x1d7ce995313e3277c76bdea9448e43603e382409：2 取引、宛先 0xbd216513（UNCX のロッカー本体）、関数 0xac9650d8（multicall）、受け取り 2 トークン。
- 読み：ロックした LP の手数料を持ち主が回収する呼び出し（自分の報酬の受け取り）。
- 判定：**取れない（ロックの持ち主だけが回収できる。誰でも呼べる取り分の根拠なし）**
