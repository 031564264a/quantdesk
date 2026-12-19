# 提案：本番 liq_flash_l2 の見張りの条件を変える（借入の上限 5,000 ドルを外す・取れない「ゾンビ」の借り手を見張りから外す）（費用 0、researcher 12-20 00:05）

Claude-Session: researcher-pc。コードは変えていない（liq_flash_l2 は動いている本番 bot。直すのは live-ops／Opus。入れると qd-sync が再起動する）。
前提：[revert-trace](2026-12-18-revert-trace.md)（失敗の中身を trace で分ける提案。まだ入っていない）、problems P36・P36b・P60。

## 仮説
liq_flash_l2 は 2 日以上「試算プラス 0・送信 0」。原因は速さや中継より前に、**見張る相手の選び方**にある：
- A. `DEBT_MAX = 5000`（bot.py 49 行。借入の合計が 5,000 ドルより多い借り手は見張らない）。直近 24 時間で利益が大きかった清算は、どれもこの上限より大きい。
- B. 見張りは HF の低い順に最大 200 人（WATCH_MAX、full_scan 487〜489 行）。HF が 1 を大きく下回るのに誰も清算しない借り手（担保が換金できない「ゾンビ」）が順位の上に居座り、1.00〜1.05 の「これから清算される」借り手を押し出す。しかも試算の回数をほぼ全部ゾンビに使っている。

## 測定（wiki status/、12-19 23:25〜23:32 JST。サーバーが中継の RPC で取った値）
| 項目 | 値 | 出典 |
|---|---|---|
| 本番 send・Arbitrum | 候補 3,723・sim_ok 0・sim_revert 17,770（full:nodata 15,993＝90%）・**watching 200（上限いっぱい）** | status/live_liq_flash_l2.stats_send.json（updated 1797690593） |
| 本番 send・Polygon | 候補 2,988・sim_ok 0・sim_revert 30,344（full:nodata 26,988＝89%）・watching 117 | 同 |
| 本番 send・Base | 候補 **0**（245,699 ブロック）・watching 187 | 同 |
| 試し打ち dryrun・Base | 借り手 60,811 を見て候補 **0**（184,487 ブロック） | status/live_liq_flash_l2.stats_dryrun.json |
| 他人の Aave v3 清算（7 日） | Base 0xA238… 47 件・Arbitrum 0x794a… 25 件・Polygon 0x794a… **台帳に無し**（v2 の 0x8dff… 1 件だけ） | status/event_ledger.json の top |

### 失敗の見本は 12-15 から同じ借り手
revert_samples（send と dryrun）の借り手は 4 人だけで、12-18 の提案のときと同じ：
| チェーン | 借り手 | 借入 → 担保 | 借入 / 担保（ドル） | 失敗の種類 |
|---|---|---|---|---|
| polygon | 0x3360b113… | USDT → DPI 0x8595… | 603 / 8,194 | full:nodata（500）・Error(string)（10000）・**MustNotLeaveDust**（dryrun） |
| arbitrum | 0x9647793d… | EURS 0xd22a… → WETH | 976 / 1,008 | full:nodata（500）・Error(string)（10000） |
| arbitrum | 0xe38c63e2… | EURS → WETH | 2,225 / 2,645 | full:nodata・half:Error(string) |
| ethereum | 0xe0022f5f… | USDT → wstETH | 228 / 184 | full:nodata（3000）・Error(string)（500） |

- Polygon の 0x3360… は担保が借入の 13 倍あるのに HF < 1 で、Aave v3.3 の清算が HF の確認より後の MustNotLeaveDust まで進んでいる（dryrun）＝**清算はできるが、DPI を USDT に替えるプールが無い（または薄い）ので誰も取らない**と読める。Aave が DPI を担保から外した（清算の閾値 0）ゾンビの疑い。
- 「nodata」はスワップのルーターが、コードの無いプール（その手数料の段階のプールが無い）を呼んだときの失敗の形と一致する（Solidity の高水準の呼び出しはコードの無い宛先で理由なしにリバートする）。**未確認**（下の RPC の依頼で確かめる）。

### 他人が取った大口は DEBT_MAX の外（status/markets.json の evidence）
| 市場 | 取引 | 返した借入 | 純益 | 取った相手 |
|---|---|---|---|---|
| aave_base | 0x0cd1c1022c89…（ブロック 72,250,601） | **9.09 WETH**（cbBTC 担保、Morpho のフラッシュローン＋v3 プール 0xec3c… で替える） | **725.87 ドル** | 0xd12810b1…（同じブロック） |
| aave_ethereum | 0xbb2e4fd2df1b…（ブロック 26,660,859） | **5.25 WETH**（WBTC 担保） | **326.55 ドル** | 0x68119328… |
| aave_ethereum | 同じ取引の 2 件目 | 0.366 WETH | 22.64 ドル | 同 |
| aave_base | 0xf85e7c7f445a… | 0.0143 WETH | 0.31 ドル | 0x8697690f… |
| aave_base | 0xe09c8fec3668… | 0.0012 | 0.07 ドル | 0x139a46da… |
- 5 件の純益の合計 1,075 ドルのうち、9.09 WETH と 5.25 WETH の 2 件（1,052 ドル＝**98%**）は、返した額だけで 5,000 ドルを超える（Aave の清算は借入の半分まで返すのが普通なので、借入の合計はさらに大きい）。**liq_flash_l2 は今の設定では、この 2 件を見張りにすら入れない。**
- 取れなかった記録：上の 2 件とも bucket は same_block（値段が動いたブロックで取られた）。上限を外しても速さで負ける可能性はある。それは won_race / lost_race で別に測る。

### RPC の依頼（この回に出した。答え待ち＝未確認）
- `requests/rpc/pc-20261220-0005-flashl2-polygon.json`：0x3360… の getUserAccountData（HF）、Uniswap v3 factory の getPool(DPI, USDT / WETH, 100・500・3000・10000)
- `…-arbitrum.json`：0x9647…・0xe38c…・0x0451… の HF、getPool(WETH, EURS, 4 段階)
- `…-base.json`：0x541f55bb…（725 ドルを取られた借り手）の清算 1 ブロック前（72,250,600）の getUserAccountData＝借入の合計
- `…-ethereum.json`：0xe0022f5f… の HF、0xdd2336db…（326 ドル）の 1 ブロック前（26,660,858）の借入の合計
- 次の回で答えを読み、表の「未確認」を直す。

## 直し方（道具ではなく設定。費用 0。担当は live-ops／Opus）
1. `DEBT_MAX` を外す（または 1,000,000 ドル）。損の上限は変わらない：フラッシュローンはリバートすれば損はガス代だけ（guarantor: flashloan_revert）、送る前の試算（eth_call）と閉じ込めの確認も今のまま。大口でスワップが薄ければ試算がリバートして送られないだけ。
2. ゾンビを見張りから外す：同じ借り手が **全部の経路で N 回（例 20 回）続けて試算失敗**したら、その借り手を full_scan の見張りの候補から 24 時間外す（今の wait は最大 3,600 秒で、1 時間ごとに最大 3 担保×2 種類×10 経路＝60 回の eth_call を永遠に繰り返す）。
3. 見張りの順番を「HF の低い順」から「HF が 1 に近い順（1.00〜1.05 を先）＋ HF < 1 は試算が通ったことのあるものだけ」にする。

## 期待効果
- Base・Ethereum の Aave で 24 時間に 1,052 ドル出た大口の清算が、見張りに入る（今は 0）。取れる割合は速さ次第で、今は出せない（same_block で取られている）。1 件でも試算プラスが出れば、本番の「送る」までの関門を初めて通る。
- 試算の回数のおよそ 9 割（full:nodata）が減り、RPC（live レーン）の枠が空く（[live-lane-capacity](2026-12-18-live-lane-capacity.md) の問題も軽くなる）。

## 測り方（前後比較）
- 前：上の表（send：Arbitrum sim_revert 17,770・Polygon 30,344・Base 候補 0・watching 200/117/187、試算プラス 0）
- 後：入れて 3 日後の同じ値。加えて「見張りに入った借り手のうち、markets.json の evidence（他人の清算）の借り手と一致した数」「試算プラスの数」「sim_revert のうち nodata の割合」

## やめる条件
- 3 日で Base・Ethereum の候補が 0 のまま → 見張りの条件ではなく借り手の集め方（send は The Graph の鍵が無く借り手 1,457 人）が原因と記録し、[borrower-index-full](2026-12-18-borrower-index-full.md) の方へ移る。
- 大口で試算プラスが出ても毎回 same_block で負ける → 速さの道具（Flashblocks・送り先の経路）の提案へ移る。

## オーナーにお願いすること
- なし（費用 0。設定の変更は live-ops／Opus が行う。損失の上限・limits.yaml は変えない）
