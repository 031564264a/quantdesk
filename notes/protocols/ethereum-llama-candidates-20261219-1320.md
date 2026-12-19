# ethereum：DefiLlama 調査の earner_candidates のうちノートの無かった残り 22 プロトコル（2026-12-19 13:20 JST 偵察役・scout-pc）

## 仮説
Ethereum の候補 66 プロトコルのうち、TVL の小さい 22 件（5.6 万ドル以下）はノートが無い。サーバーの値（送り主・呼び出し先・関数・受け取ったトークン）と台帳だけで、公開の入口の利用者・既に仕分けた相手を落とせる。

## 測定（読むだけ。RPC は呼んでいない）
出典：wiki status/llama_survey/ethereum.json（head 26,657,471・直近 2,000 ブロック、tools/llama_survey.py が中継の RPC で作った値）。「受領書」の列は前の回の答え（notes/ledger/batch-20261218-1805.md）で読んだ数字。それ以外は**未確認**。

| プロトコル（TVL USD） | 送り主 | 呼び出し先・関数 | 回数 | 受け取り | 受領書（前の回） | 判定 |
|---|---|---|---|---|---|---|
| fractional-art（55,701） | 0x96b8d1f3 | 0x6c859977・0xdf40224a | 2 | 0x6f57a131・WETH | 未確認 | 保留（依頼） |
| hourglass（53,813） | 0x5ecc8a88 | 0x9fc77f42・0x88c1e895 | 2 | WETH | 未確認（0x9fc77f42 は notes/earners にあり・フラッシュローンの借り手の名簿にも出る） | 保留（依頼） |
| orion（51,827） | 0xf958627c | 0x337685fd・0xfa74fd43 | 2 | 0x0258f474 | 1 回・輪で未知トークンが増える・ガス 2.1e-5 ETH | 値段待ち（u_earner_verify） |
| spot-cash（49,912） | 0xc0ffeeba | 0xe08d97e1・0x1d23a9c4 | 5 | WETH | 4 回で WETH +0.00026・ガス 0.00016 ETH | まねない（台帳済み。取り分がガスと同じ・速さ勝負） |
| sofa.org（42,267） | 0x36185b07 | 0x4cfc3a41・0x67bc251a | 2 | 0x57b96d4a | 未確認 | 保留（依頼） |
| radioshack（35,742） | 0xbe866376 | 0x559cedf0・0x03462a79 | 2 | WETH | 未確認（itrust・vesper と同じ送り主＝複数プロトコルのトークンをまたぐ bot） | 保留（12-18 の依頼と同じ相手） |
| krystal（34,219） | 0x85553c73 | 0xc36442b4（Uniswap v3 の NFT 管理）・decreaseLiquidity 0x0c49ccbe | 2 | AAVE・WETH | — | まねない（自分の LP を引き出す利用者） |
| smartcredit（23,648） | 0xdffd7090 | 0x881d4023（MetaMask の swap ルーター）・0x5f575529 | 3 | 0xac3e0184 | — | まねない（公開の入口の利用者） |
| truefi（21,632） | 0xae2fc483 | 0x1f2f10d1・0x2b2f5d09 | 2 | WETH | 2 回で USDC +190.5・WETH +0.436・ガス 0.00052 ETH | まねない（台帳済み ethereum-0xae2fc483：速さ勝負） |
| sandclock（18,996） | 0x48899739 | 0x66017d22・0x5f788d65 | 2 | 0x6dea81c8 | 未確認 | 保留（依頼） |
| parallel-super-app（14,886） | 0x8d1627dc | 0xf41b389e・0x16d36ad2 | 3 | WETH | notes/protocols/ethereum-gondi-v3.md と同じ相手（WETH +2.71、返済の受け取りか借入・未確認） | 保留（gondi のノートで追う） |
| 同上 | 0xc31cc0a2 | 0x00000000 000068f1（Seaport 1.6）・fulfillBasicOrder 0xfb0f3ee1 | 3 | WETH | — | まねない（NFT の売買の利用者） |
| 同上 | 0xd2295010 | 0xc36442b4・0x0c49ccbe | 2 | USDC・WETH | — | まねない（自分の LP の引き出し） |
| skate-amm（292） | 0x7556699a | 0xca0a2515・multicall 0xac9650d8 | 2 | WETH | 未確認 | 保留（依頼） |
| hedgey（15） | 0x58792748 | 0x89c878d8・Safe の execTransaction 0x6a761202 | 2 | 0xa29c9a74 | — | まねない（自分の Safe からの受け取り＝権利確定の請求の形） |
| temple-dao（1） | 0x4c521367 | 0x9008d19f（CoW の GPv2Settlement）・settle 0x13d79a0b | 2 | TEMPLE・USDC | 3 回 swap（DAI +550・USDC −550 ほか） | 取れない（CoW の solver は許可制） |
| knightrade（0） | 0x5d8d9668 | 0x87870bca（Aave v3 Pool）・borrow 0xa415bcad | 3 | 0x6df1c1e3・USDT | — | まねない（借入＝one_sided） |
| deltausd（0） | 0x7cf56078 | 0x691bc3e4・0x174dea71 | 2 | 0x8d0d000e・USDC | 未確認 | 保留（依頼） |
| axia-protocol（0） | 0x61289bc3 | 0x45a490cc・0xfc26fc00 | 2 | WETH・BAL・0x793786e2・LINK | 1 回で WETH +0.525（関数 0xfc270140）・ガス 5.0e-5 ETH | 値段待ち（notes/earners にあり。関数番号が毎回違う＝MEV bot の形） |
| pond0x（0） | 0x00000027 | 0x42e213a3・0x2b66c643 | 3 | 0x423f4e61・WETH | 5 回で USDC +0.066・WETH +0.050・ガス 8.8e-5 ETH | まねない（台帳済み ethereum-0x00000027：速さ勝負） |
| sync-network（0） | 0x82347158 | 0xc6c11f32・0x4e589c84 | 2 | SYNC・UNI-V2（0xbb2b8038）・USDC | 未確認 | 保留（依頼） |
| hector-treasury（0） | 0x4ed78170 | 0x1b8b73c4・0x627dd56a | 5 | WETH | 4 回で WETH +0.0021・ガス 0.0021 ETH | まねない（台帳済み：純益がガスと同じ） |
| velora（0） | 0x15cd6324 | 0xbd216513（Uniswap v4 の PositionManager の見込み・未確認）・multicall 0xac9650d8 | 2 | USDC | — | まねない見込み（自分の LP の操作） |
| alcor-bridge（0） | 0x9de08679 | 0xb0a50dd6・0x3697c55a | 2 | USDT・USDC | 未確認 | 保留（依頼。ブリッジの受け取り＝one_sided の見込み） |

（22 プロトコル・24 候補。まねない 11・取れない 1・値段待ち 2・保留 10）

## 出した依頼（答えは次の回）
`scout-20261219-1320-eth-llama-tail`：未知の送り主 8 宛の Transfer（ブロック 26,655,471〜26,657,471 を 1,000 ずつ・16 呼び出し。12-18 の 2 万ブロックは invalid_params だった）と、呼び出し先 8 件の eth_getCode。

## 結論
- Ethereum の候補 66 プロトコルは、これで全部にノートか一覧の行がある（個別ノート 35・12-18 の一覧 11・この一覧 22、重なりあり）。
- この 22 件に「取り手あり（まねられる）」は 0。受領書で数字のある 7 件は、速さ勝負の MEV bot（純益がガスと同程度）か CoW の solver。
- Ethereum の本番は limits.yaml の max_gas_gwei=0（オーナーの変更が要る）。作る候補にはしない。保留 10 件は答えが来たら 1 行ずつ埋める。
