# ethereum-treehouse-protocol：Treehouse Protocol（rank 90・TVL 約 3,200 万ドル）

（2026-12-18 15:00 JST、Opus 定期の偵察。入力 wiki status/llama_survey/ethereum.json の earner_candidates＝サーバーが中継 RPC で直近 2,000 ブロックのログと受領書から出したもの。この回は受領書の中身を読めていない＝純益は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：アダプタ 8 件（Balancer Vault 0xba122222 を含む）。Balancer のイベント 0x2170c741 が 564 件＝アダプタに Vault が入っているため Balancer 全体を拾っている。
- 候補 0x5ed864e8…：宛先 0x9008d19f（CoW 決済）、関数 0x13d79a0b、wstETH を受け取る＝CoW solver。
- 判定：**取れない（CoW solver。アダプタの Balancer Vault は共通の本体なので次から外すべき＝提案）**
