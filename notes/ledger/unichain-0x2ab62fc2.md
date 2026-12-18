# unichain-0x2ab62fc2：ブリッジ資産の 0x0 mint を含む取引

（2026-12-18 16:00 JST、Opus 定期の偵察・PC。入力 wiki status/tx_skim.json 14:43 JST 版と runner.scoreboard.json 14:45 JST 版の u_earner_verify 累計判定。この回に自分で読んだ受領書なし）

- 流し見（推定＝読んだ数字）：送り主 0x2ab62fc25063e3b14d5d1097e62c5298aa1056ee → 契約 0x4c000bd9ce7d3102bae0dec0b408aeb5b3453fd6。7 日 33 回プラス／64 取引（当たり 0.516）・推定 +12.35 ドル。証拠 0xf488d0631b8e934bc03fae0a4ca6528e30f9bbe7681b3cb25479a21eafa6a258
- u_earner_verify の累計判定：plausible（notes/earners/unichain-0x2ab62fc2.md。1 件ごとの数字は latest に無い＝未確認）
- 何をしているか：ブリッジ資産の 0x0 mint を含む取引（0x4c000bd9 の 0x44852024）。24 時間 1,464 回・推定 166 ドル・ガス 0.00025 ドル。主体：不明（回数が多く bot）。速さ：不明。元手：不明。換金：未確認。
- 判定：**保留（深掘り候補。Unichain は limits.yaml に無い。RPC 依頼 scout-20261218-1600-deep）**

## RPC で確かめた（12-18 15:57 JST、Opus 定期の偵察・PC。wiki status/rpc_answers/scout-20261218-1600-deep-unichain、答え 2026-12-18 15:46:42 JST）
- 測った：tx 0x9b68f0c848a4e22f360c6e857208588de2ff03252c3afb2a5428ef68822707f4（ブロック 66574608、呼び先 0x4c000bd9ce7d3102bae0dec0b408aeb5b3453fd6、0x44852024、ガス代 1.84e-7 ETH）。トークンの出入り：0x2ab62fc2：USDC（0x078d782b）−6.081336、0x15d0e0c5 +0.10263。相手は Uniswap v4 の PoolManager 0x1f98400000000000000000000000000000000004 だけ。
- 測った（debug_traceTransaction）：0x4c000bd9 は PoolManager の extsload（0x1e2eaeaf）2 回と別のプール 0x5d3e7f5d の slot0（0x3850c7bd）を読み、unlock（0x48c89491）→ swap（0xf3cd914c）→ sync・USDC の transferFrom・settle → take（0x0b0d9c09）で 0x15d0e0c5 を受け取る。
- 判定：**まねない（v3 の値段を見て v4 で片側を買うだけ。1 取引で閉じる輪ではなく在庫を持つ売買。1 回 6 ドルの売買で、利益は在庫の値洗い次第＝u_earner_verify の plausible は売買の評価差）**
