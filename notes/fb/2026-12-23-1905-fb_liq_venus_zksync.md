# fb_liq_venus_zksync：zkSync Era の Venus Core の清算（元手なし。契約つき・未デプロイ）

2026-12-23 19:05 JST、builder-fable-pc（Fable 5.2）。まねた相手 0xec06c27b382807acfbfe58652eadb74008c15169
（notes/earners/2026-12-23-zksync-single-liquidator-0xec06c27b.md）。数字は公開 RPC（tools/rpc_quick.py）で読んだ。

## 仮説
相手と同じ流れ（0.01% のプールの flash で借りる → liquidateBorrow → redeem → SyncSwap で売る → 返す）を置けば、
値下がりの日に、割れてから数十秒残る件（11-21 の形）を取れる。

## 測定
**相手の取引の受領書から読んだ借り方と換金の道**
| 取引（ブロック） | 借りる | 清算 | 売る | 残り |
|---|---|---|---|---|
| 0xbb434cc2…033c（73232293） | PancakeSwap v3 USDC/USDC.e 0x3aef05a8（0.01%）の flash で 3,312.58 USDC.e（手数料 0.331） | vUSDC.e 0x1af23bd5 → vWETH 0x1fa916c2 を redeem（2.4798 WETH。運営へ 0.118） | SyncSwap 0x80115c70 で 3,570.77 USDC.e | +257.86 USDC.e |
| 0xeb413ec7…7ebe（73229570） | USDC.e/USDT 0x3832fb99（0.01%）の flash で 561.34 USDT | vUSDT 0x69cda960 → vWBTC 0xaf8fd83c を redeem | SyncSwap 2 段：0xb3479139（WBTC→WETH）→ 0xd3d91634（WETH→USDT）で 593.32 USDT | +31.93 USDT |
| 0x6e148caa…ba32（73036635、11-21） | 同じ 0x3832fb99 の flash で 500.53 USDT | vUSDT → vWBTC | SyncSwap で 510.68 USDT | +10.10 USDT（**別の清算者 0x5ae15eab**。送り主 0x736b788d） |

- ガスは 115 万・139 万・129 万（0.04525 gwei、0.000052〜0.000063 ETH ＝ 約 0.15〜0.2 ドル）。
- 市場（getAllMarkets 9 つ）：vWBTC・vWETH・vUSDC.e・vUSDT・vZK・vUSDC・vwUSDM・vwstETH・vzkETH。closeFactor 0.5、報奨 1.1、
  minLiquidatableCollateral 100 ドル、protocolSeizeShare 5%。借金の総量（12-23 19:00）：USDT 116,246・USDC.e 81,265・USDC 46,807・WETH 181 個。
- ログの形（実物で確かめた）：Borrow は topics[1] が借り手。LiquidateBorrow（0x298637f6）は topics[1..3] が清算者・借り手・担保の vToken。
- 契約は置ける：ContractDeployer 0x8006 の allowedBytecodeTypesToDeploy() = 1。

**過去のブロックでの再現（live/Contract.sol を state override で仮に置いた eth_call。ガスの前）**
| 件 | 相手 | うちの契約・同じ返済額（1 つ前） | 2 つ前 | 単位が自分で選んだ額（1 つ前） |
|---|---|---|---|---|
| 0xbb434cc2 | +257.859385 USDC.e | **+257.859377** | +306.30 | 返済 3,317.46 → +258.23 |
| 0xeb413ec7 | +31.929564 USDT | **+31.929564** | まだ健全（0x095bf333） | 返済 562.46 → +31.97 |

- 「単位が自分で選んだ額」は、単位の read_liquidity → positions_of → pick_pair → simulate を 1 つ前のブロックに向けて動かした結果（借り手・担保・道・借りる先を単位が選んだ）。
- **誰にも先を越されなければの額。** ノートのとおり 12-03 からは割れた次のブロックで取られている。勝率は入っていない。
- 単位の step() を今の zkSync で 1 回（読み取り 8 回・8.5 秒・errors 0）：市場 9、直近 40 万ブロックに借り手 3 人・清算 3 件（3 件とも 0xec06c27b）。割れた人 0。

**テスト**：tests/test_fb_liq_venus_zksync.py 15 件（anvil に Venus 型のまねを置き、利益がちょうど合う・最低利益に 1 足りなければ取り消し・
割れていない人は取り消し・本当に置いて送ると owner に利益が届き契約に何も残らない・step を丸ごと動かして won_race・30 秒の途中で割れた人を拾う）。

## 結論
- paper に出す。契約（VenusFlashLiquidator）と live.yaml も付けた。確認は作った本人以外がする。
- 速さの工夫：余裕（liquidity）500 ドル未満の人を 30 秒の中で 2.5 秒おきに読み直し、割れたらその場で試算する（POLL_*）。道は SyncSwap の工場から前もって引く。
- **本番に要るもの**：live/ai_live.py の CALLBACKS に `pancakeV3FlashCallback`（PancakeSwap v3 のプールが必ず呼び返す名前。契約は「いま借りているプールからだけ」を確かめている）。
  無い間は静的検査が「owner 以外が呼べる」と言ってデプロイされない。この回では触っていない（判定役が足す）。CASH の zksync は足りている（USDC・USDC.e・USDT）。
- 弱い所：(1) 借り手の一覧は単位が自分でさかのぼる（公開ノードの広いログは直近しか返さず、前もって並べられなかった。4,000 万ブロックを 2 万ずつ・1 回 4 つ ＝ 約 4 時間）。
  (2) 借金が WETH・ZK などの人は借りる先を置いていないので見ない（unsupported_debt）。(3) 担保 100 ドル未満は liquidateAccount だけなので見ない。
  (4) USDC の借金は、売る道が SyncSwap の WETH/USDC（0x7e30d17c。深さは未確認）だけ。

## 次に見るもの
成績表の borrowers・read_once・scan.back（さかのぼりが進むか）、sec（20 秒台なら POLL を短く）、値下がりの日の race_cum と candidates の result。
