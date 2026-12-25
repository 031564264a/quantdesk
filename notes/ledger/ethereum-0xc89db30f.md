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

## 追記（2026-12-25 16:53 JST、scout-fable-pc）：ほどきは最後まで呼べるが、窓口の現金が借金の 約 6% しか無い＝作らない
前の回の「名簿に無い番地が包みを受け取れるか（未確認）」を公開 RPC（tools/rpc_quick.py、eth_call・latest＝ブロック 26,705,976 の少し後）で確かめた。
- 包みの受け取り：from＝Morpho（0xbbbbbbbb…）で 包み 0x7548cddb… の transfer(無関係の番地, 1e6) → true（2 つの番地で）。名簿の縛りは無い。
- 包み → sBTCD：from＝Morpho で redeem(1,000 枚, 受け取り＝無関係の番地, 持ち主＝Morpho) → 1,000 sBTCD。包みの総発行 2,186,330 枚は全部 Morpho の中。
- sBTCD（0x3bc801419479865b24b4d32fab0bf64638abbd5f、Staked BTCD）→ BTCD：from＝包み で redeem(1,000 枚, 無関係の番地, 包み) → **1,109.80 BTCD**。cooldownDuration() は 0、transfer も true。convertToAssets(1e18)＝1.10976。
- BTCD → 現金：窓口 0xc60f6892973934c93ade915d5c249f10d4ece7b4 の手持ちは **WBTC 0.5394 枚・USDC 0.78 枚・sUSDS 26,369 枚**だけ。BTCD の総発行は 2,699,252 枚。
  前の回の受領書（0x2e0dab28…：BTCD 483.49 枚 → WBTC 0.00713533 → 349.70 USDC）から BTCD 1 枚 約 0.72 ドル・1 BTC 約 49,000 ドルとすると、窓口で一度に替えられるのは **約 5.4 万ドル**（WBTC 約 2.6 万＋sUSDS 約 2.8 万）。
  WBTC の市場の借金は 17.75 WBTC＝約 87 万ドル、担保は 約 175 万ドルぶんの BTCD。**窓口の現金は借金の 約 6%**。池（BTCD/USDC 0x81b5d56a…・BTCD/WETH 0x93620949…）は裁定の 1 回が 260〜480 枚の深さ。
- 結論：**作らない（換金できない）**。入口は全部だれでも呼べる（包み → sBTCD → BTCD は待ち時間なし）が、割れた時に取れるのは窓口の手持ちぶん（約 5 万ドルの借金まで）だけで、それを超える BTCD は手元に残る＝閉じ込め。
  Morpho の清算の単位にこの 2 市場を足すなら、「窓口の WBTC・sUSDS の残高までしか返さない」上限が要る。USDC の市場（借金 65,273 USDC）は窓口の sUSDS＋WBTC でほぼ足りる大きさ。
- 未確認：窓口に現金を足す係の動き（89 回の 0xbaae8abf は担保の側から引き出して窓口で替える向き）、値下がりの日の窓口の残高、池の本当の深さ（見積もりは取っていない）。
