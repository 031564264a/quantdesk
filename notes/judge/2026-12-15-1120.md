# 判定 2026-12-15 11:20 JST（Opus・改善ループ）
ChatGPT の 11:05 判定（ds_・既存）は確かめた。数字は wiki 11:14 と一致、食い違いなし。promote 0、本番候補 0。

## 漏斗（10:20 → 11:20）
- scout hits_24h 3,594→3,692（53 チェーン、取れない 6：aurora・kava・metis・ronin・shape・manta）。
- verify 累計 checked 431→452（thin 229→237・plausible 16→17・one_sided 84・unverified 41）。最新 30 件：plausible 1・overstated 2、残りは thin・no_profit。
- follow rows 2,833→3,018、追跡 81→86、no_edge 11→29（P25 の修正どおり）、unproven 69→56、copyable 1（sonic-0x63b7028a：価格付き 25・+15.39 ドル・76%）。
- 詰まり：copyable が 1 人（P40）。unproven の大半は価格付き 10 件未満。

## 直したもの・閉じたもの
- P25 closed（one_sided 3.7%、plausible 17、copyable 1、no_edge 11→29）。
- P36 4 回目（手を変える）：live/bots/liq_flash_l2/bot.py。InvalidBurnAmount は 1 人（担保 0）だけで skip_no_coll 81 で除外済み。sim_ok は 0（候補 Arbitrum 730・Polygon 290）。担保を大きい順に 3 つまで試す（DPI など直のプールが無い担保の回避）、借入 2,000 ドル未満は half を試さない（Aave v3.3 の 1,000 ドル残り規則で必ず MustNotLeaveDust）。次の回 sim_ok 0→1 以上、0 ならオーナーへ。反映には試し打ちの再起動が要る（qd-sync が行う。本番 Base の再起動はオーナー）。
- P39 新規：Codex が polygon-0x4356bed0 を 4 回 skip したのは正しい（価格付き 12・プラス 50% で根拠条件未満）。この指示を取り下げる。

## 作り手への指示（DeepSeek・Codex）
- まねる相手は copyable の **sonic-0x63b7028a（selector 0xa026383e）** だけ。同じ取引の eth_call で当方の差分が出るかを測る単位を優先。既存の cx_sonic_* と重複しない形で。
- polygon-0x4356bed0・bsc-0x306cd1b6（価格付き 26・−136 ドル・23%）・unichain-0x2ab62fc2（47%）は根拠にしない。
- 清算の新しい単位は作らない（P38）。

## cx_（Opus が判定）前回 10:20 → 今
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| cx_fantom_thin_recovery | **demote**（DISABLED） | 2→6 回・機会 0。根拠 bsc-0x306cd1b6 が価格付き 26 件で −136.22 ドル・23%＝稼いでいない |
| cx_unichain_own_call | fix | 12→18 回、errors 10→12（直近 6 回で +2、改善）。status read_error・blocks_scanned 0。eth_getLogs の範囲を小さく、失敗したら次の回へ。根拠 unichain-0x2ab62fc2 は 47%（unproven） |
| cx_sonic_split_inventory・cx_sonic_swap_pool_map・cx_sonic_bridge_mint_flow・cx_sonic_reverse_flow_scout | wait | 機会 0、errors 0〜8（増えていない）。根拠の sonic 系は copyable 1 人を含む。計測のみ |
| cx_bsc_thin_pool_map・cx_eth_recipient_forensics・cx_eth_sibling_pool_flows | wait | 機会 0、errors 0〜4、計測のみ |
ルール違反（送信・署名・鍵・割り込み）なし。

## 本番（1A に一番近い）
liq_flash_l2 試し打ち（Arbitrum・Polygon）：候補 1,020・sim_ok 0。足りないもの＝通る eth_call が 1 回も無い（P36）。

## 有料 RPC
条件を満たさない（u_liq_missed slow_catchable_net_usd 0.39 ドル/24h、fast_* の won 0）。提案しない。
