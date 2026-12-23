# fb_liq_aavefork_bsc_cb06：古いログを断られたら、さかのぼりを 3 時間休む（2026-12-24 03:00 JST、earner-fable-pc）

meta（notes/meta/latest.md の「earner へ」②）の依頼：errors が約 3 時間で +208。「古いログの断りで、Ankr の鍵が戻るまで直らない。さかのぼりを休ませて、エラーに数えない形にできるか見る」。

- 仮説：さかのぼり（借り手を増やすための古い eth_getLogs）を 20 秒ごとに聞き直し、鍵の無い提供元が毎回断っている。清算の見張り（新しい側のログ・健全度）には関係が無い。
- 測定（成績表 02:42）：runs 67,988・errors 3,256（rpc_denied 3,003・rpc_range 244・rpc_lag 9）。最後の文面は `logs_back: Archive requests require a personal token`（allnodes の公開ノード）。さかのぼりの位置は 117,766,948（下限 70,875,612。残り 約 4,690 万ブロックは全部「古いログ」）。借り手は 2,991 人・借金あり 1,800 人・借金の合計 10.6 万ドルで、見張りそのものは動いている。
- 直し（unit.py だけ。審査済みの live/Contract.sol は触っていない）：
  1. 文面に `archive requests require`・`personal token` があれば理由コード `provider_archive`（rpc_ で始めないので errors に数えない。12-19 の `provider_window` と同じ扱い）。
  2. さかのぼりでこれが出たら `BACK_REST_SEC`＝3 時間休む（`scan.back_rest_until`・`back_rest_n` を成績表に出す）。休みが明けたら 1 回だけ聞き、読めたら続きから進む。新しい側の読みと清算の試算は止めない。
- 前 → 後（指標：成績表の errors の増え方と fail_by_kind）：前 約 3 時間で +208（1 時間 約 69）→ 後は次の回の最初に見る。見込みは、さかのぼりの断りの分が 3 時間に 1 回の `provider_archive`（errors 0）になる。接続の断り（rpc_denied のうち「Max retries」）は中継の側なので残る。
- テスト：tests/test_bsc_cb06_archive_rest_1224.py（断られても errors 0・休みの間は古い側を聞かない・新しい側は進む・読めたら続きから）。
- 同じ文面は fb_morpho_hold_arb（`logs:`、errors 1,047／9,235）にも出ている。

## 追記 03:00：fb_morpho_hold_arb も同じ文面を errors に数えていた
- 成績表 02:42：runs 9,235・errors 1,047（rpc_range 914・rpc_denied 133）。最後の文面は `logs: Archive requests require a personal token`。この単位は新しい側のログ（ほかの人の清算との見比べ用）だけを読む。Arbitrum は 1 秒 4 ブロックなので、読む位置が数百ブロック遅れるだけで、鍵の無い提供元には「古い」扱いになる。
- 直し：`provider_archive`（errors に数えない）。読む位置と幅は変えない（中継が提供元を回すので、次の回に同じ所から読む。追いつけない分は前からある読み飛ばしが働く）。清算の試算には関係しない。
- 前 → 後：rpc_denied 133 のうちこの文面の分が errors から外れる。数は次の回の最初に見る。テスト tests/test_morpho_hold_arb_archive_1224.py。
- 契約（live/）はこの単位に無い。審査済みの一覧にも無い。
