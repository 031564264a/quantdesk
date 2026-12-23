# 作った：fb_liq_mendi_linea（Linea の Mendi＝Compound v2 型の清算。12-24 03:10 JST、builder-fable-pc）

数字は tools/rpc_quick.py linea（公開ノード linea-rpc.publicnode.com・rpc.linea.build。読むだけ）。

## 仮説
Mendi の清算（約 6.5 日で 753 件・返済 約 9,697 ドル・取り手 21 者。notes/earners/2026-12-24-linea-mendi-liquidators.md）のうち中口は、
Aave v3 のフラッシュローン（手数料 0.05%）で借りて、相手と同じ Etherex の集中流動性のプールで売っても、ガスの後に残る。

## 測定
### 1. 読んだ定数（latest）
| 項目 | 値 |
|---|---|
| getAllMarkets() | 9 市場（meUSDC・meUSDT・meWETH・meDAI・meWBTC・mewstETH・meezETH・meweETH・mewrsETH。依頼の番地と同じ） |
| closeFactorMantissa | 0.5e18（借金の半分まで） |
| liquidationIncentiveMantissa | 1.08e18（上乗せ 8%） |
| meUSDC.protocolSeizeShareMantissa | 0.028e18（取った担保の 2.8% は市場の取り分 → 手取りの上乗せは 約 5.2%。相手の「返済の 4〜5%」と合う） |
| oracle | 0x05b1b5b09251355fdeb13c768987ab750d2c6865 |
| underlying() | meUSDC → USDC 0x17621186…、meWETH → WETH 0xe5d7c2a4…、meUSDT → USDT 0xa2194392…（meDAI 以降は単位が起動のたびに読む。手では未確認） |

### 2. 相手の道（受領書）
- 0xb4da5b5d…（0x5a043bce、ブロック 32,796,161）：借り手 0xade62b4c… の借金 120.28 USDC のちょうど半分 60.141855 USDC を返し、0.043418827 WETH を受け取り、
  Etherex の WETH/USDC プール 0x90e8a5b8…（工場 0xae334f70…、fee 1000、tickSpacing 50。いまの残高 WETH 約 58.7・USDC 約 9,023）に 0.041587563 WETH を払う。残り 0.001831264 WETH。借りるのはプールの swap の中（手数料なし）。
- 0x1186d567…（0x7eaa6066、ブロック 32,796,164）：借り手 0x124920d8… の借金 926.6 USDT のうち 401.970685 USDT を返し、0.289878972 WETH を 0x7160570b… で 418.703181 USDT に替える。残り 16.712397 USDT、ガス 919,062（0.001412669 ETH＝約 2.13 ドル）。

### 3. 相手の清算を 1 つ前のブロックで再現（この単位の契約を state override で置いた eth_call、rpc.linea.build）
| 取引 | 1 つ前のブロックの借り手 | この単位の結果 |
|---|---|---|
| 0x1186d567…（ブロック 32,796,163 で試す） | shortfall 5.27 ドル（割れている。2 つ前は割れていない） | 返済 401.970685 USDT・WETH → USDC（Etherex 0x90e8a5b8）→ USDT（Etherex 0x35521ec6）で **利益 12.054362 USDT**（ガス前）。USDC → USDT を Uniswap v3 0x5856edf9 にすると 11.912114 USDT。相手は 16.712397 USDT |
| 0xb4da5b5d…（ブロック 32,796,160 で試す） | 割れていない（liquidity +0.72 ドル） | LiquidateFailed(3)＝Comptroller が断る。**再現できない**（同じブロックの中の値段の更新の後に取られた＝同じブロックの勝負） |
- 0x1186d567 のガスの見積もり（eth_estimateGas）は 1,477,267。相手のガス価格 1.537 gwei・ETH 1,507 ドルを当てると 約 3.42 ドル → **残り 約 +8.6 ドル**（相手は +14.58）。相手より 4.66 USDT 少ないのは、Aave の手数料 0.20 USDT と 2 段で売る分。
- WETH/USDT の直のプール 6 つ（Uniswap v3 の fee 100・500・3000、Etherex の tick 5・10・50）は、この返済では SwapShort か取り消し（浅い）。2 段だけが通った。
- 返済を上限（半分＝462.8 USDT）にすると Mendi が LIQUIDATE_SEIZE_TOO_MUCH で断る（担保が足りない）。単位は担保の 98% までに抑え、だめなら 1/2・1/5・1/10 を試す。
- 残っていた長さ：0x1186d567 は 1 ブロック前だけ割れていた（約 2 秒）。30 秒おきの paper では間に合わないことが多い（race_cum で測る）。

## 作ったもの
- `bots/fb_liq_mendi_linea/unit.py`：fb_liq_moonwell_op の写し。変えた所は、Linea の定数、借りるのは Aave v3 の Pool だけ（SRCS=(1,)）、プール探しは集中流動性だけ（Uniswap v3・Etherex。中継は WETH・USDC・USDT）、
  返済 2 ドル未満と残り 0.05 ドル未満は dust_skipped、依頼は利益が WETH・USDC・USDT で残る組だけ（ほかは non_cash_no_intent に数える）、
  古いログを断られたら errors に数えず 3 時間休む（provider_archive・provider_window）、L1 の分 0。
- `live/Contract.sol`：fb_liq_moonwell_base の CForkLiquidator と 1 字も同じ（テストで確かめる。新しい行は 0）。`live/live.yaml`：linea、args は Morpho 0・Aave v3 の Pool・WETH。atomic_revert。
- `tests/test_fb_liq_mendi_linea.py`：29 件（スキップ 0。anvil・forge で、まねの市場とプールに契約を置いて「清算 → 売る → 返す → 利益」「最低利益に届かなければ取り消し」を動かす分を含む）。

## 結論
- 前の値：Mendi を見る単位 0 本 → 後の値：1 本（過去の中口 1 件を 1 つ前のブロックで再現：+12.05 USDT、ガス後 約 +8.6 ドル）。
- 期待は小さい：1 週間の受け取りの合計は目安 400〜800 ドルを 21 者で分ける。割れてから取られるまでが 1 ブロック（約 2 秒）の件が多い。
- live/ を付けた（契約は既に確かめ済みのものと同じ）。本番に載せるかは判定役。

## 未確認
- 中継の paper/linea での動作（借り手が集まるか・古いログを読めるか）。この PC からは単位そのものを本物のチェーンに当てていない（契約と道だけ再現した）。
- DAI・WBTC・wstETH・ezETH・weETH・wrsETH を Aave v3（Linea）から借りられるか、担保がそれらのときに集中流動性のプールで売り切れるか（売れなければ取り消しになるだけ）。
- 0x7160570b（相手が WETH → USDT に使うプール。factory()・fee() が取り消される＝別の種類）と SyncSwap。使えれば 2 段より 4 USDT ほど良くなるはず。
- 静かな日の件数と勝率。

## 次の回の最初に見るもの
- 成績表の fb_liq_mendi_linea：markets が 9 か、borrowers・shortfall_accounts、fail_kind（provider_archive・rpc_*・dust_skipped・sim_revert_*）、race_cum、non_cash_no_intent。
- lost_race が多ければ：割れそうな人（余裕 1 ドル未満）が居る間だけ 1 回の中で読み直す形（fb_liq_morpho_op）にする。SwapShort が多ければ 0x7160570b の種類を調べて道に足す（契約の行が増えるので判定役の確かめが要る）。
