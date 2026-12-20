# DefiLlama 調査の候補の残り（OP Mainnet 6・Polygon 1）の仕分け（2026-12-20 21:50 JST、scout-pc）

道具：wiki status/llama_survey/{optimism,polygon}.json（サーバーの tools/llama_survey.py が中継の RPC で読んだ値）。自分では RPC を呼んでいない。notes/ にまだ名前の無かった earner_candidates のうち、資金のあるチェーン（OP・Polygon）のものを読んだ。

| チェーン | プロトコル（slug） | 送り主 | 呼び出し先 | 回数 | 関数 | 差し引き（測った値・サーバー） | ガス(wei) | 判定 |
|---|---|---|---|---|---|---|---|---|
| optimism | sushiswap-v3 / sushi-bentobox | 0x1bdf07d87aa19e18dc18a942c3f754827f9f141e | 0xc43fd459 | 2 | 0x2504561c・0x25079753（毎回違う＝データを関数名に詰める型の bot） | WETH +8.03e9 wei（約 0.00003 ドル） | 3.35e9 | まねない（ちり。プールの Swap に乗る裁定の bot、1 回あたり 1 セント未満） |
| optimism | sushiswap-v3 / sushi-bentobox | 0x1d2a714500007e77844188409fd9527f507c8167 | 0xc43fd459 | 2 | 0x253a1f88・0x253513e1（同上） | WETH +1.42e10 wei | 4.84e9 | まねない（同上。同じ呼び出し先） |
| optimism | lemma | 0x4f545cddadeae9431054cedd705cac0b08a55e9f | 0x551c92e9 | 2 | 0x00000000 | WETH +9.68e9 wei | 4.17e9 | まねない（ちりの裁定の bot。lemma 本体には触れていない＝Transfer で引っかかっただけ） |
| optimism | tangible-rwa | 0x3cb88e77d160e4909428f98581e874e79f2784d0 | 0x551c92e9 | 2 | 0x00000000 | WETH +6.11e9 wei・TNGBL 小 | 4.36e9 | まねない（上と同じ呼び出し先 0x551c92e9 の別の送り主。ちり） |
| optimism | infinite-trading-protocol | 0xc99112aa12514b6ebb8d7c1f0c6f172fa7da7d7f | 0x70fbad54 | 2 | 0x64000999・0x04000999 | OP +0.00546・USDC +0.001 | 7.14e11 | まねない（ガスの方が大きい。差し引きマイナス見込み） |
| optimism | angle | 0x4bd355458b34ff51a80f3b21e40cf006f162b355 | 0x7dfa1898 | 3 | 0x6a1f48f8 | USDC +61 wei（0.00006 ドル） | 1.54e10 | まねない（ちり） |
| polygon | opium | 0x55265d954c2133bab412fc22082683281b348000・0xe64a9017… | 0xc36442b4（Uniswap V3 の NFT の位置の管理） | 2 | 0xb88d4fde（safeTransferFrom）・0xac9650d8（multicall） | WETH・WBTC の小さな増え | 7.0e17・1.9e17 | まねない（LP の位置の出し入れ＝利用者。アダプタのアドレスが共用の NFT 管理なので opium とは無関係） |

結論：7 プロトコル・8 送り主はすべて「まねない」（ちりの裁定 5・ガス負け 1・利用者 2）。OP の 0xc43fd459・0x551c92e9 は 1 回 1 セント未満の裁定の bot の入口で、quantdesk の本番のガス（1 取引 数セント）では取れない。取れなかった記録として残す。

## 追記（同じ回、残りの名前の無い候補）
| チェーン | プロトコル | 送り主 | 呼び出し先・関数 | 回数 | 差し引き（サーバー） | 判定 |
|---|---|---|---|---|---|---|
| base | krystal-auto-farm-vault | 0xf7a2d98501af7a328922338a8232ec6c729fc109 | 0x921f8e32・0x51085b27 | 2 | USDC +2,998・WETH +2.0（出す側なし） | まねない（片方向の受け取り＝自分の預け入れの引き出し） |
| base | krystal-auto-farm-vault | 0x32a5fb05b9f5eb0c64f68affcd1c33ebbe763c26 | 0x82792268・0xb5007d1f | 2 | 0xd4dd9e2f +595（出す側なし） | まねない（片方向の受け取り） |
| polygon・ethereum | krystal-auto-farm-vault・ufarm-digital | 0x053641db・0x4dbeb0b5・0x85553c73・0x85f742f5 | 0xc36442b4（Uniswap V3 の位置の管理）collect 0xfc6f7865・decreaseLiquidity 0x0c49ccbe | 2 | 手数料の小さな受け取り | まねない（自分の LP の手数料の回収） |
| plasma | stargate-v2 | 0xe77beecf・0xa8c416e5 | 0xf29e3c4c・0x334987c8 | 5・3 | 0x6100e367 +7.6e13・+1.4e13（ちり） | まねない（ちり） |
| monad | uniswap-v2 | 0xa7ba884561771e707f7f29bd5388b77f1e470daf | 0x4ec87b66・0xf752ef6c | 2 | 2 トークンの受け取りだけ・ガス 1.3 MON | まねない（片方向の受け取り） |
| ethereum | frax-ether・parallel-staking・templedao・stake-dao-yield・vesper-v1・orion-pools・curve-dex | 0xbe660024・0x8d1627dc ほか | — | — | — | 既出（notes/protocols/ethereum-frax-finance.md・ethereum-gondi-v3.md・ethereum-llama-candidates-20261219-1320.md）。slug の名前が違うだけで同じ送り主 |

これで llama_survey の earner_candidates 246 行のうち、notes に送り主か slug の無い行は 0（Robinhood の snuggle・noxa-fun は 21:25 の batch で保留済み）。
