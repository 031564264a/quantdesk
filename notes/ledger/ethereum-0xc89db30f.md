# ethereum Morpho Blue の市場 0xc89db30f2cf64a953e99eff269246cb5454e7b023ca21db2edfa69abac08c988・0x40214ed9806ea22527049b7d2f0398d140a0793f72b9b4ac674e5527a1044963（担保＝Wrapped sBTCD）

2026-12-25 16:35 JST、scout-fable-pc。BTCD の窓口（notes/protocols/ethereum-btcd.md）のもう一方の呼び手の受領書から拾った。市場の番号も担保の番地もノート・bots に無かった。読んだのは tools/rpc_quick.py（公開 RPC。idToMarketParams・market・position・oracle の price()）。

| 市場 | 借りる通貨 | 担保 | LLTV | 借金の合計 | 貸し出しの合計 | 借り手 |
|---|---|---|---|---|---|---|
| 0xc89db30f… | WBTC | Wrapped sBTCD 0x7548cddb59182bc536e79496ee9cc35b6d5627b8（oracle 0xee670b56030ab39d7c81866df6e94990bc4e5657） | 77% | 17.7496 WBTC | 19.7859 WBTC | 1 者：0xf8f226da66244f89e70c5b5d1a5c5b0d505eb1d8（担保 2,186,330 枚・借金は市場の 100%・**HF 1.544**） |
| 0x40214ed9… | USDC | Wrapped sBTCD 0xec1c5a043a6eb6453ef29eddb0ea428eb5a4ce85（oracle 0x943993941e3877d8d708be19702d849a245047ef） | 77% | 65,272.75 USDC | 71,721.82 USDC | 1 者：0x7667e481da5c6b8906e58a2b0114d7506099885c（担保 161,696 枚・借金は市場の 100%・**HF 1.536**） |

- 何をしているか：BTCD の側の運用の契約 2 つが、包んだ sBTCD を担保に WBTC・USDC を借りている。係（0xc53376985f98a7d9fa25b3b53a22492179b802da・0xdd7acc89e0cd7882ab8a4302493c6b42d7254704、関数 0xbaae8abf）が担保を引き出して窓口で WBTC・USDC にし、割合を戻す（21 日で 89 回）。
- 測定（WBTC の市場の借り手の HF を、12,000 ブロックおき 13 点＝20 日ぶん、昔のブロックの eth_call で）：1.532〜1.546。借金は 14.75 → 17.75 WBTC、担保は 173 万 → 219 万枚に増えたが、HF は毎回 1.54 前後に戻されている。値段（担保 1 枚の WBTC 建て）は 1.62e-5〜1.72e-5 の間。その前の 3 点は読めず（未確認）。
- 清算の出番：借り手はどちらも 1 者で、係が毎日のように HF を 1.54 に戻す。線（1.0）まで担保の WBTC 建ての値段が 約 35% 下がる（＝BTC が担保に対して 約 54% 上がる）必要がある。
- 換金：担保は 包み → sBTCD → BTCD → 窓口 0xc60f6892…（WBTC・USDC）で、同じ取引の中でほどけることを係の受領書で見た（0xdc63222a979926c8e3b904019947156b07f62babfeace806ac0e465f5d3ca9ce）。包みのほどきは通る見込み（16:36 に追記：持ち主を Morpho・受け取り先を無関係の番地にした redeem(1e18) の eth_call が 2 つの包みとも 1e18 を返した。maxRedeem(Morpho)＝2,186,330 枚・161,696 枚）。包みには許可の名簿らしい関数がある（0x51fb012d＝1、0x3af32abf(借り手)＝1・0x3af32abf(無関係の番地)＝0。名前は whitelistEnabled・isWhitelisted の推測で、預け入れの側の制限とみられる）。名簿に無い番地が包みを受け取れるか（清算で担保を受ける時の transfer）と、sBTCD（Staked BTCD、AccessControl つき）のほどきに待ち時間があるかは **未確認**。
- 判定：**保留（作らない）**。借り手 1 者・HF 1.54 を係が保っている。割れるのは係が止まった時だけ。借金は 約 17.75 WBTC ＋ 6.5 万ドルと大きいので、Morpho の清算の単位が市場を自動で拾う形なら番号 2 つを足す価値はある（ほどきが呼べるかを先に確かめる）。
