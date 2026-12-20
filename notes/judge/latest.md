# 判定 2026-12-20 09:50 JST（Opus・paper-judge-pc）

前回は 08:50 JST。成績表は wiki の 23:45 UTC 版 → 00:45 UTC 版（09:45 JST）を比べた。数字はサーバーが中継の RPC で取った status/runner*.scoreboard.json だけを使った（新しい RPC 依頼なし）。

**promote 0・demote 3・fix 0・ほかは wait 継続。**

## demote（DISABLED を作った）
| 単位 | runs | 機会 | positive / verified | 理由 |
|---|---|---|---|---|
| fb_liq_surge_arb | 295→355 | 26→33 | 0 / 0 | runs≥300・プラス 0。清算可能 3 人を毎回試算してマイナス（sim_negative 25→31）、第三者清算 0。前回予告どおり |
| fb_liq_morpho_arb | 1172 | 58 | 0 / 0 | runs≥300・プラス 0。機会は全部 sim_revert_swap / no_route 55（換金ルート無し） |
| fb_liq_morpho_hyperevm | 997→1057 | 283→283 | 0 / 0 | runs≥300・プラス 0。sim_revert_swap 283・price_unreliable 3100→3340。換金ルートが直る見込みが立つまで止める |

ai_reviewed でない単位なので規則どおり止めた。前回までは「換金ルート待ち」で wait にしていたが、1 時間で機会が増えず（hyperevm 283→283）待つ根拠が弱い。

## 前回との差（wait 継続）
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 9384→9471、verified 9→9 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4476→4476、verified 8 | wait |
| fb_liq_moonwell_base | runs 6749→6868、errors 890→907、verified 1 | wait |
| fb_liq_moonwell_split_base | runs 698→758、verified 4→4 | wait（申請済み） |
| 審査済みの fb_liq_*・fb_redeem_base_6b29 | runs 増、機会・positive 変化なし。errors は rpc_denied のみ | wait（ai_reviewed の見張りなので止めない） |
| ds_*（thin_backrun_gnosis 11252→11580 ほか） | 推定のプラスのみ、同一取引の試算なし | 前回どおり。DeepSeek は使わない指示のため直さず判定のみ |
| cx_* | 全単位 positive 0、機会の増加なし（self_dust 104・own_call 61・small_repeat 12） | wait |

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 4、申請済み）。足りないのは送る直前の試算の最新の再確認（本番側 ai_live.py が毎回行う）。新しい申請なし。
