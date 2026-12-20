# DefiLlama 調査の候補でノートに無い送り主 13 人（12-20 18:40 JST、scout-pc）

出どころ：wiki の status/llama_survey/{arbitrum,bsc,optimism,polygon}.json の earner_candidates と senders（サーバーの tools/llama_survey.py が中継の RPC で取った値。窓は各チェーン head の手前 2,000 ブロック）。全候補 320 行（重なり含む）のうち、notes/ に送り主の先頭 8 桁が無いもの 13 人をここで仕分けた。ここでは RPC を呼んでいない。調査の進み（index.json）：今回の巡回で 15 チェーン、TVL の 93.7%、候補のあるプロトコル 112（あいかわさんの一巡は TVL 98%）。

| チェーン | プロトコル | 送り主 | 呼び出し先・関数 | 調査の値の差し引き（2 回、ガス込みでない） | 判定 |
|---|---|---|---|---|---|
| bsc | Velora | 0x33f38c08 | 0xd48cadd0・0xcf586c5c / 0x9b5c1ee5 | USDT +450.23、0x444045b0 +1.705、ガス 0.0000979 BNB | **保留（片側の受け取りが大きい。払い戻しか報酬かを確かめる）** → 依頼 scout-20261220-1840-llama-bsc-33f38c08 |
| bsc | basedbid | 0x1c0fee96 | Uniswap v3 の NonfungiblePositionManager 0x7b8a01b3 | 0x444045b0・USDT・0x1b379a79 | まねない（LP の手数料・払い戻し＝自分の資金） |
| bsc | Opium | 0x892f42aa | 0x7b8a01b3・multicall（0xac9650d8） | USDT・0x3ee2200e | まねない（同上） |
| bsc | Velora | 0xe85d0fd0 | 0x7b8a01b3・collect（0xfc6f7865） | 0xfe2dd2d5 | まねない（同上） |
| optimism | CreateMyToken | 0xa07c3c71 | 0xc36442b4・multicall | USDT | まねない（同上） |
| polygon | Krystal | 0x053641db | 0xc36442b4・collect | WBTC・WETH | まねない（同上） |
| polygon | Opium | 0xe64a9017 | 0xc36442b4・multicall | 0x2ab0e9e4 | まねない（同上） |
| bsc | MING | 0x130919ae | 0xeb91d9ed（0x84da2c7b）・公開のルーター 0xb300000b | 12 種以上の少額のトークン、ガス 0.0003 BNB | まねない（少額のトークンを集めて売る形。公開のルーター経由） |
| bsc | MING | 0x02b01e2c | Multicall3 0xca11bde0・aggregate3（0x82ad56cb） | 10 種以上（0x94be0bba +9.31、0xfe189e97 +3.23 など値段未確認）、ガス 0.0045 BNB | まねない見込み（Multicall3 でまとめて回収する自分の報酬の形。1 回のガスが約 1.5 ドルと重い） |
| arbitrum | Knightrade | 0x80af020c | 0x5283bece・0x474cf53d / 0x80500d20 | 0xe50fa9b3 +0.264（値段未確認） | まねない見込み（運用の保管庫の出し入れ） |
| optimism | SushiSwap V3 | 0x1d2a7145 | 0xc43fd459・関数番号が回ごとに変わる | WETH +1.4e-8 | まねない（小さい・速さ勝負の MEV の形。18:30 の 0x1bdf07d8 と同じ呼び出し先） |
| optimism | Lemma | 0x4f545cdd | 0x551c92e9・0x00000000 | WETH +9.7e-9 | まねない（小さい。0x551c92e9 を呼ぶ送り主はこれで 3 人＝1 者の bot） |
| optimism | Infinite Trading Protocol | 0xc99112aa | 0x70fbad54・0x64000999 / 0x04000999 | OP +0.0055、USDC +0.001 | まねない（小さい） |

結論：13 人のうち 12 人はまねない（LP の自分の資金 6、少額の回収 2、運用の保管庫 1、小さい速さ勝負 3）。bsc 0x33f38c08 だけ片側の受け取りが USDT 450 と大きいので、証拠の取引を探す依頼を出した（答えは次の回）。
