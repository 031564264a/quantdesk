# Arbitrum の DefiLlama 調査：最初の 60 行（12-19 19:40 JST、scout-pc）

出どころ：wiki 19:32 版 status/llama_survey/arbitrum.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。head 534,743,171・直近 2,000 ブロック・RPC 1,328 回のうちエラー 24）。ここでは RPC を呼んでいない。

| 行 | プロトコル | TVL(USD) | 判定 | 根拠 |
|---|---|---|---|---|
| 4 | Fluid（fluid-lending） | 147,065,932 | 取れない（薄い裁定・速さ勝負） | 契約 3 本でイベント 0x4d93b232 が 13 件・取引 7 件。候補の送り主 0xb093bfe9 は 0xe200007f… あてに 2 回で USDT +0.071・USDC +0.355、ガス 0.000141 ETH。0x3b774d3c は 1 回で USDT +0.024・USDC +0.0004、ガス 0.0000106 ETH。どちらも notes/earners に 12-15 からある薄いプールのバックランの相手（u_earner_verify の判定 one_sided、流し見の推定 −6.07 ドル/日）。0xb4bf4348 は USDC −15,560.92・USDT +15,570.99 の 1 回の売買（利用者） |
| 3・6・13・26・35 | Morpho・Uniswap・Dolomite・Stargate・Chamber | 152,663,345〜3,963,875 | 候補なし（no_candidate） | 2,000 ブロックの間に、片側の受け取りを 2 回以上した送り主がいない |
| 42・51・55〜60 | Aera・Royco・Balancer・LFJ・Veda・DeltaPrime・Jones DAO・Orai | 1,844,369〜807,691 | **未確認**（時間切れで読めていない） | reason が error・error が空文字。回の持ち時間 780 秒の時間切れ（notes/problems.md の P96） |

残り：no_logs 28・adapter_unreadable 9・no_address 5・no_contract_on_chain 3・legal_no_touch 1。
結論：最初の 60 行にまねる相手はいない。Fluid の 2 人は既に台帳にある薄い裁定で、1 回 0.4 ドル以下・ガスとほぼ同じ。
