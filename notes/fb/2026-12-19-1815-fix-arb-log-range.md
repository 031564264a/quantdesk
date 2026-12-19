# 12-19 18:15 Arbitrum の 2 単位：ログが幅で断られ続けていたのを直す（作り手 builder-pc）

## 仮説
中継の先の提供元（返事に blockvectra の URL）が eth_getLogs の幅を「logs_range_too_large」か「invalid_params」で断る。単位は invalid_params を幅のせいと見ず、下限も 500 なので、狭められずに失敗し続けている。

## 測定（成績表 runner_ds.scoreboard、wiki 12-19 18:02 JST 版）
| 単位 | runs | errors | 内訳 | scan |
|---|---|---|---|---|
| fb_liq_euler_arb_0a1e | 1,998 | 1,195 | rpc_denied 1,194（logs_fwd: invalid_params） | chunk 5,000 のまま。fwd 534,690,496／head 534,727,204＝**36,708 ブロック（約 2.5 時間）遅れ** |
| fb_liq_aavefork_arb（本番の一覧にある単位） | 3,084 | 1,038 | rpc_range 998（logs_fwd: logs_range_too_large） | chunk 500（下限）。fwd は head の 420 手前 |
同じ返事はほかの単位にも出ている（fb_liq_silo1_base rpc_range 473／1,473、fb_morpho_hold_arb 909／3,035、fb_liq_moonwell_split_base 32／16 回）。fb_morpho_hold_arb は幅 100 で読めている。

## 直し（前 → 後）
- 幅の下限 MIN_CHUNK：500 → 100。
- 「invalid_params」でも幅を半分にする（前は rpc_denied に数えるだけ）。
- 新しい側の 1 回の読み FWD_CHUNKS：4 → 8（幅 100 でも 60 秒ぶん＝約 240 ブロックより多く読める）。
- テスト：tests/test_fb_liq_euler_arb_0a1e.py・test_fb_liq_aavefork_arb.py の test_invalid_params_on_logs_also_halves_the_range。

## 次に見る数字
fb_liq_euler_arb_0a1e：scan.chunk（5,000 → 300 以下）、head − scan.fwd（36,708 → 300 以下）、errors ÷ runs（0.60 → 下がるか）。fb_liq_aavefork_arb：scan.chunk（500 → 100〜250）、rpc_range の増え方（1 回あたり 0.32 → 0.05 以下）。

## 単位の外の原因（提案。作り手は中継に触っていない）
提供元ごとの幅の上限（Arbitrum・Base で 100〜300 ブロックと読める。未確認）を中継が知っていれば、単位ごとに狭める必要は無い。中継で「幅の大きい eth_getLogs は上限の大きい提供元へ回す／分けて読む」形にすると、清算の単位 10 個以上の errors が減る（P92 の続き）。

## 18:26 訂正（wiki 18:16 JST 版で見直し）
- fb_liq_euler_arb_0a1e の「36,708 ブロック遅れ」は 18:02 版の一時点の値。18:16 版（runs 2,013・この直しが入る前）では fwd 534,730,455／head 534,730,456 で**追いついていた**（幅 5,000 のまま。中継が提供元を回して通った回に読めた）。
  ＝ 遅れは出たり消えたりする。失敗の数（rpc_denied 1,199／2,013 回＝ 6 割の回でログが 1 回断られる）は変わらず事実。直しの効き目は「head − scan.fwd の最大」と「rpc_denied の増え方（1 回あたり 0.6 → 0.1 以下）」で見る。
- fb_liq_aavefork_arb は 18:16 版でも rpc_range 1,000／3,099・幅 500 のまま（直しが入る前）。
