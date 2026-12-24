# 金庫の持ち分（ERC4626）と元の通貨が両方入った Curve のプールを、工場の一覧から全部読む（2026-12-24 11:15〜11:23 JST、scout-pc）

道具：tools/scout_batch_erc4626gap.py（状態だけ。ログは要らない）。
仮説：古い・忘れられたプールに、定価で戻せる持ち分が割り引きで残っている（Spectra の PT が 97 日残っていたのと同じ形）。
測定：9 チェーン（base・arbitrum・optimism・polygon・sonic・avalanche・gnosis・bsc・hyperevm）と ethereum のプール 計 7,288 個、組 116 個。量 7 通りで、買って戻す・作って売るの両方向を計算した。fraxtal は公開ノードが無く読めていない。

| チェーン・プール | 計算上の残り（ガスの前） | 戻せるか（確かめ方） | 判定 |
|---|---|---|---|
| ethereum 0xe41be7b340f7c2eda4da1e99b42ee1b228b526b7（apyUSD／apxUSD、560 万＋745 万） | 2,492 apxUSD | 契約に unlockToken() 0x93775e2dfa4e716c361a1f53f212c7ae031bf4e6 があり、待ちつきの引き出しとみられる。プールを from にした redeem も取り消し（0x64a0ae92） | 取れない見込み（同じ取引で戻らない。待ち日数は未確認） |
| ethereum 0x2c7a1b4950fe369e79fb3471284d4a4e66fbea76（元の通貨 0x15700b564ca08d9439c58ca5053166e8317aa138） | 1,796 | redeem は未確認。記憶では価値を失った安定通貨で、額は評価額 | 触らない |
| ethereum 0xf05bc5c38a8f5e3d98c72f11bc59e713f8a32228（ynRWAx／USDC） | 1,395 USDC | maxRedeem ＝ 0、redeem も取り消し | 取れない |
| base 0xa9d6867c347b8b5f395b8421fb31710b8fb21a16（持ち分 0xca72827a3d211cfd8f6b00ac98824872b72cab49／USDC） | 347 USDC | maxRedeem ＝ 0、redeem も取り消し | 取れない |
| ethereum 0x25a637c80ad90177d0b3ff28aa2d3f74f7165ccb（strUSD／trUSD） | 52.6 | redeem は取り消し（0xf50a3b52 ＝ OperationNotAllowed()） | 取れない（待ちつき） |
| ethereum 0x2c7c98a3b1582d83c43987202aeff638312478ae（stUSDS／USDS） | 5.97（作って売る側） | maxDeposit ＝ 0 | 取れない（作れない） |
| ethereum 0x81301848168bae6add206aa50052e247cb366d3a・arbitrum 0xf36c256c78334a724c761d50f7636e1a4827da0e（YieldFi の yUSD） | 5.4・4.5 USDC | paused | 取れない |
| ethereum 0xc4c5e8edb69100108c428e88329039b715e3aad1（sVUSD／VUSD） | 4.4 | maxRedeem ＝ 0 | 取れない |
| ethereum 0xe8f41b56170abf2bc9ffa3704fd6179dc896298a（lstRZR／RZR） | 1.81 RZR | redeem の試算は通る | まねない（小さい） |
| ethereum 0xb1a3edb33e06743b0efd82b30337604a9be11fb3（sYUSD／YUSD） | 1.51 YUSD | redeem の試算は値を返すが、cooldownDuration() ＝ 604,800 秒（7 日）。その場で YUSD が届くかは未確認 | まねない（小さい。下） |

sYUSD は 1 日 2 回・74 日分（150 点、全部読めた）を並べても残りがいつも 1.45〜1.95 YUSD ＝ だれも取らない。ガスより大きく見えるのに残っているものは、戻せないか、契約を置く費用に合わないか、のどちらかだった。

結論：10 チェーンの Curve には、その場で戻せて 5 ドルを超える割り引きは無い。同じ見方を Balancer・Uniswap v3 のプールに広げるのは未着手。「計算だけの黒字」はここでも 10 件中 8 件が戻せない。redeem の試算を必ず先にする。
