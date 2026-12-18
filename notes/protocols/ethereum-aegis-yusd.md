# ethereum-aegis-yusd：Aegis YUSD（rank 87・TVL 約 3,300 万ドル）

（2026-12-18 15:00 JST、Opus 定期の偵察。入力 wiki status/llama_survey/ethereum.json の earner_candidates＝サーバーが中継 RPC で直近 2,000 ブロックのログと受領書から出したもの。この回は受領書の中身を読めていない＝純益は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：アダプタ 1 件（YUSD 0x4274cd72）。ログ 24・受領書 12。
- 候補 0x49406f6d…：宛先 0x9008d19f（CoW Protocol の決済）、関数 0x13d79a0b（settle）、USDC を受け取る。
- 読み：CoW の solver（許可制）の決済。
- 判定：**取れない（CoW の solver は許可制）**
