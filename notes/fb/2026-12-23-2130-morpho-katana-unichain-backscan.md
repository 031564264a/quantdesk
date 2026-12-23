# fb_liq_morpho_katana・fb_liq_morpho_unichain：昔の Borrow のさかのぼりが中継に断られ続けるのを直した（12-23 21:30、earner-fable-pc）

## 仮説
成績表（21:22）の 2 単位に同じ形のエラーが出ていた。借り手を昔のログから覚える「さかのぼり」が、中継の幅の上限を知らずに広げては断られている。
- katana（62 回）：`back:log range 500000 needs more than 40 chunks of 100; ask for a smaller range`
- unichain（6 回・エラー 2）：`back:log range 125000 needs more than 40 chunks of 1000`

## 測定（コードと成績表から）
- 前の作り：断られたら幅を 4 分の 1、通ったら 2 倍（上限 50 万）。中継の上限は「40 回 × 提供元の 1 回の幅」＝ Katana 4,000 ブロック・Unichain 40,000 ブロック。
  Katana は 4,000 → 8,000（断り）→ 2,000 → 4,000 → 8,000（断り）… と回り、**3 回に 1 回は断られ、1 回あたり平均 2,000 ブロック**しか進まない。残り 約 3,840 万ブロックに 約 19,200 回（30 秒おきで 約 160 時間）。
- Unichain の古いログは、依頼 earner-20261223-2135-morpho-7d-unichain の答えで「Archive requests require a personal token」（中継の提供元が古いログを持たない）。この断りは幅を狭めても通らないので、前の作りでは毎回エラーを数え続ける。

## 直し
1. 断りの文から上限（40 × N）を読み、`back_cap` として覚える。次からその幅で読み、それ以上に広げない。この断りはエラーに数えない。
2. 「Archive requests」「missing trie node」「pruned」の断りは、さかのぼりだけ 30 分休む（エラーに数えない。位置は動かさない）。新しい側の見張りは変えていない。

| 指標 | 前 | 後（テストで確かめた値。サーバーの数字は次の回） |
|---|---|---|
| Katana の 1 回あたりの進み | 平均 2,000 ブロック（3 回に 1 回は断り） | 4,000 ブロック（断り 0） |
| Katana の残り 3,840 万ブロックの見込み | 約 160 時間 | 約 80 時間 |
| Unichain の古いログの断り | 毎回エラーを 1 つ数える | 30 分に 1 回だけ聞き、エラーに数えない |

テスト：tests/test_fb_liq_morpho_katana.py・test_fb_liq_morpho_unichain.py に `test_scan_back_learns_relay_limit_and_pauses_without_archive` を足した（2 ファイルで 32 件通過）。契約・依頼の形は変えていない。

## 分かったこと（Unichain）
- 同じ依頼の答えで、**送る直前の確かめ 3 つ（eth_createAccessList・eth_simulateV1・debug_traceCall）は中継の Unichain で全部通った**。閉じ込めの確認は動く見込み（zkSync のようにはならない）。
- 直近 7 日の Liquidate の印は中継では読めなかった（古いログなし）。過去 24 時間の上乗せ 111 ドルの 1 件（清算者 0x04402f01）の取引は**未確認**のまま。Unichain の借り手は、単位が新しい側の Borrow から覚える分と SEEDS の 6 人だけ＝**古い借り手は見えていない**。
  次の手：Morpho の position を、12-05 の答えに出た市場 5 つについて、Supply/Borrow の印ではなく別の出どころ（金庫の中身・別の提供元）で埋める。

## 追記（21:35）：Unichain の古い借り手を Morpho の公開 API からも覚える
- 仮説：古いログが読めないので、単位は SEEDS の 6 人と新しい Borrow しか見ていない（成績表 21:22：watching 0）。Morpho の公開 API は Optimism・Polygon の単位（fb_liq_morpho_op ほか）が同じ問い合わせで使っている。
- 直し：`refresh_api`（chainId 130、健全度 1.25 以下、10 分おき、足すだけ）。API が Unichain を返さない・落ちているときはエラーに数えず 30 分後に聞き直す。
- **未確認**：この PC からは Web を使わないので、API が chainId 130 を返すかは確かめていない。次の回に成績表の `api_added`（足した人数）・`api_ok_t`・`api_note` を見る。前の値：n_known は SEEDS の 6 人。後の値：次の回。
- テスト：`test_refresh_api_adds_old_borrowers_and_is_soft_on_failure`（足す・間隔・落ちたとき）。
