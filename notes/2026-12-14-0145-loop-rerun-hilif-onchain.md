# 改善ループ（再実行）2026-12-14 01:45 JST：EC2 再起動後の確認 → liq_paper_morpho_hilif の清算の読み取りをオンチェーンに / Aave v3 の稼ぎ手 3 件

オーナーが EC2 を一時停止・再起動したあとの再実行。

## 状態（wiki 01:30 JST）
- サービス：qd-relay・qd-runner・qd-bot-liq-paper・qd-bot-liq-morpho はすべて active（qd-sync は実行中）。空きメモリ 305MB。
  中継は 01:15 JST に再起動しており、各単位の last_error の「Connection refused」はその時のもの（以後エラー数は増えていない）。
- 01:30 JST の status には、01:30〜01:40 JST の push（liq_paper_aave の資産ごとの推定、liq_paper_euler、中継の -32701）はまだ入っていない。
- DeepSeek（01:24 JST）：promote 1（keeper_paper_beefy）、fix 10、wait 6、demote 1（liq_window_gold）。

## DeepSeek との違い
- keeper_paper_beefy の promote には同意しない。Base の 114 ドルは callReward の読み違いの疑いが強い（Beefy の呼び出し報酬は収益の 0.05%＝1 回の収益 約 22 万ドルが必要。
  01:20 JST の別セッションが 5 ドル超を suspect 扱いにした）。suspect の検証が済むまでは promote の材料にしない。
- atomic_arb_arb1 の fix：エラーは中継再起動の時の 1 回だけ（errors 0 のまま）。直す必要は無い。

## 0. 稼いでいる主体（Dune 9244832、Aave v3 チェーン別、9/4〜12/3）
- arbitrum-0x8ad1ae9d：ボーナスの 89% が 1 つの呼び出し先（送信者 159）→ OEV の受け口か共通ルーター（未確認）。速さ勝負で不可。
- polygon-0x705dfa3a：送信者 757・1 位 19%、平均 289 ドル/回、平常月 0.5〜2.5 万ドル → 既存の liq_paper_aave で確かめる。
- avalanche-0x2c08916e：1 位 43%・上位 5 者 84%、平常月 2 万ドル超 → 上位が強く取れない見込み。既存の単位で lag を測る。
→ 新しい単位は作らない（どれも既存の liq_paper_aave の市場）。

## A. 直したこと：liq_paper_morpho_hilif の「誰が取ったか」（DeepSeek fix）
- 測定：成績表で 12 周回中 errors 24。last_error は Morpho API の `Cannot query field "transactions" on type "Query"`（API のスキーマ変更）。
- 変更：API の transactions をやめ、Morpho Blue の Liquidate ログを中継の eth_getLogs で読む（チェーンごとにカーソル、1 周回 2 万ブロックまで、範囲エラーは半分に割る）。
  lltv は idToMarketParams で市場ごとにキャッシュ。Morpho Blue のアドレスは API の morphoBlues から（失敗時は Base だけ既知の 0xBBBB…EFFCb）。
  理論ボーナス ≒ 返済 × (LIF − 1)（借入トークンの USD が分からない市場は liq_unpriced に数える）。テスト追加（topic0 = 0xa4946ede…）。
- 次の回で見る：errors が 0 に近づくか、liq_source が onchain になるか、Base・Robinhood の liqs_hilif と winners。
