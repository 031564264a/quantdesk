# DefiLlama 調査：名前で notes に無かった候補つきプロトコル 24 行の仕分け（2026-12-21 01:00 JST、scout-pc）

道具：wiki status/llama_survey/*.json（サーバーが中継の RPC で読んだ earner_candidates・senders）。RPC は自分で呼んでいない。
index.json：tvl_share_done 0.9416・protocols_with_candidates 145・今のチェーン Hyperliquid L1（evm_no_chain_id で一覧だけ）。

## 仮説・測定・結論
- 仮説：候補つきの 297 行のうち、slug で notes に出ていない 24 行（重複を除き 18 プロトコル）に、まだ台帳に無い取り手がいる。
- 測定：送り主の先頭 10 文字で notes を引くと、ほとんどがすでに台帳か earners にある（下の表）。新しいのは hyperevm の Hyward の 1 件だけ。
- 結論：新しくまねる相手は 0。Hyward は受け取りが大きい（2,000 ブロックに 20 回で WHYPE 268.9・0xb88339cb 5,224.98（6 桁なら約 5,225）・Hyward のトークン 1,327）ので、RPC で中身を依頼した（**未確認**）。

| チェーン | slug | 送り主（呼び出し先・関数） | サーバーの差し引き | 判定 |
|---|---|---|---|---|
| hyperevm | hyward | 0xfb493d4b（0xa2940d59・0x79bd98f2、20 回） | 3 トークンを片側で受け取り | **保留**：u_earner_verify は plausible だが、前の仕分け（batch-20261219-1740）では KyberSwap 0xe21fd0e9 の利用者。Hyward の呼び出しは別口。依頼 scout-20261221-0100-hyward-0xfb493d4b の答え待ち（keeper の報酬か自分の引き出しか） |
| hyperevm | kinetiq・kinetiq-earn | 0xc875f227（0xfc4e4eb3・0x33145555） | WHYPE +0.00027 | まねない（earners/hyperliquid-0xc875f227.md、u_earner_verify は no_profit） |
| ethereum | aave-v4 | 0xf5f5f604・0xf93679f3・0x254b5fed（Spoke への multicall・0xd6bda0c0） | USDT/USDC など両側 | まねない（利用者の借り入れ・返済。清算の取り手は見えず。Ethereum は limits の max_gas_gwei 0。Base の V4 は notes/fb/2026-12-20-2150-none-base-aavev4-midnight-poly-rnt.md で清算 0） |
| ethereum | vesper-v2 | 0x54b2ece5（0x7a80de9e・0x0000c006）・0xc0ffeeba（0xe08d97e1） | WETH +0.0004・+0.0001 | まねない（MEV の裁定 bot。protocols/ethereum-vesper.md・earners/ethereum-0x7a80de9e.md。Ethereum の速さ勝負で gas 不可） |
| ethereum・arbitrum | ufarm-digital-v1/v2 | 0x4dbeb0b5 ほか（Uniswap V3 NPM 0xc36442b4・collect 0xfc6f7865） | 自分の LP の手数料 | まねない（自分の LP の回収） |
| bsc | lista-lending | 0x5ad24ed4（0x87726e9f・0x03950034）ほか 4 者 | WBNB +0.00004〜0.00025 | まねない（小さい。batch-20261218-1805・protocols/bsc-llama-20261219-1830.md） |
| bsc | squadswap-thanos | 0x840e3f52（0xd18b2423）・0x0b4923a7（ガス 0）・0x292a592c | WBNB・USDT 小 | まねない（protocols/bsc-llama-20261219-1840.md・earners/bsc-0x0b4923a7.md。0x292a592c は WBNB −0.00036 で差し引きマイナス） |
| bsc | ming | 0x130919ae・0x02b01e2c（Multicall3） | 受け取りだけ | まねない（protocols/llama-candidates-20261220-1840.md、自分の採掘の報酬） |
| bsc | qhooks | 0x9999b0cd（自分自身）・0x7612ae46 | WBNB・USDT | まねない（earners/bsc-0x9999b0cd.md・bsc-0x7612ae46.md） |
| robinhood | waddle-club・tickerspring-vaults・stonkbrokers-*・goldstein-g-funds・coinbarrel | 1〜3 回の送り主 | 受け取りだけ | まねない（TVL 0 の行、片側の受け取り。batch-20261221-0050-gather0015 に一部） |
