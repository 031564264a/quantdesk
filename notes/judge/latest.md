# 判定 2026-12-18 16:48 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 16:45 JST 版（runner・runner_ds、wiki）。比較は前回の判定が使った 15:34 版。
**promote 0・demote 1・fix 1・wait 残り全部。** 道具の単位（u_*・*_scout・*_forensics・*_map・liq_window_gold）は対象外。
（前回のノートの時刻「17:20」は別の時計。この PC の時計では今が 16:48。）

## RPC の確かめ（前回の依頼の答え）
`status/rpc_answers/judge-20261218-1720-arb-ef4a21-version.json`（research レーン、16:01 JST に回答）、プール 0xef4a21e0cf5dc8c1c41c5a578c95eedbbd36cee6 への eth_call（latest）：
| 呼び出し | 結果 |
|---|---|
| ADDRESSES_PROVIDER() 0x0542975c（v3） | execution reverted |
| getAddressesProvider() 0xfe65acfe（v2） | 0x531ce4e9f85c5a5e968a9e587609005dcb7dee37 |
| POOL_REVISION() 0x0148170e（v3） | execution reverted |
| LENDINGPOOL_REVISION() 0x8afaff02（v2） | 2 |
| 0x6a99c036 | execution reverted |
**結論：Aave v2 型。Error:45 = LPCM_NOT_ENOUGH_LIQUIDITY_TO_LIQUIDATE（担保の aToken が持つ担保の残高 < 差し押さえ額）。** 確定。

## 前回との差（15:34 → 16:45）
| 単位 | 前 | 後 |
|---|---|---|
| fb_liq_aavefork_arb | 機会 100・Error:45 31 | 機会 104・Error:45 81（revert_last：0x73a84049 HF 0.075 担保 USDT、0xec0bbf37 HF 0.194 担保 USDC.e、借入はどちらも WETH） |
| ds_thin_backrun_gnosis | 9,301 / 12,163 ドル | 9,366 / 12,177 ドル |
| ds_bridged_lag_dexscan | 195 / 10,755 | 199 / 10,995 |
| fb_morpho_hold_arb / base（verified） | 8 / 9 | 8 / 9（変化なし。17:20 の作り直しで数え方は atomic_sell） |
| cx_ink_liquidator_mirror | runs 779・errors 306 | runs 794・errors 314・latest.error = method_not_supported |

## fix（1 単位）
| 単位 | 原因 | 直したこと | 前の値 | 次に見る値 |
|---|---|---|---|---|
| fb_liq_aavefork_arb（ai_reviewed） | v2 型なので Error:45 は担保の流動性不足。HF 0.07〜0.19 の口座は担保の準備金が抜かれていて全額は差し押さえられない | liquidationCall の前に担保.balanceOf(aToken) を読み、返済額を「流動性 / 1.25」に切る（cap_by_liquidity）。切ると 0.5 ドル未満なら試算せず collateral_illiquid に数える。receiveAToken=true で逃げることはしない（引き出せない aToken が手元に残る＝sUSDX と同じ閉じ込め） | 機会 104・プラス 0・Error:45 81 | latest.liq_cum（illiquid・capped・ok）と illiquid_last。Error:45 が止まり、capped の試算にプラスが出るか |
テスト：tests/test_fb_liq_aavefork_arb.py に 2 件（cap_by_liquidity・流動性 0 の step）。全体 649 passed。
残る注意：この単位の intents の minProfit は「試算の利益の半分」でガス代を含まない。本番に進む前に直す（指示の注意どおり）。

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番 qd-live-morpho-hold-base は承認済みの別経路。17:30 オーナー指示で本番は新しい清算を送らない）。足りないもの：atomic_sell の数え方での新しい verified のプラス。

## demote（1 単位）
| 単位 | 理由 |
|---|---|
| cx_ink_liquidator_mirror | runs 794・errors 314・機会 0。前回の fix で本当の理由が出た：中継が ink で method_not_supported。単位の中では直せない |

## wait
前回の表（notes/judge/2026-12-18 17:20 版）と同じ。数字の変化は上の表のとおり、新しい verified のプラスは 0。
