# 2026-12-17 00:00〜02:30 本番の不具合と再発防止（Opus）

## 起きたこと
1. 送る係（qd-ai-exec）が 00:00 に古い版で起動したまま動き続け、struct を展開しない古いセレクタで Moonwell の依頼を「entry でない」と見送った。
2. 本番の liq_flash_l2 が live レーンで借り手を集められず（no capacity / method_not_supported / 公開ノードの履歴制限）、見張りが Base 2・Arbitrum 1・Polygon 0 人（試し打ちは 70〜126 人）。
3. 直したコードを入れても、本番が 01:21:21 に起動・コミットが 01:21:0x で「コードが起動より古い」と判定され、再起動されなかった。
4. Morpho の本番で中継の接続切れ（Connection reset）がブロックの約 4%（errors 395 / blocks 9,664）。
5. 確認する側（会話の Claude）が `git fetch origin wiki` で追跡ブランチを更新せず、wiki が止まっていると誤認した。

## 直したこと
- 再起動の判定をサーバーに届いたファイルの更新日時で比べる（deploy/qd-sync.sh。AUTO_RELEASE の間、qd-live-* と qd-ai-exec）。
- 本番の liq_flash_l2 は試し打ちの見張り（live/bots/liq_flash_l2/watch_<市場>.json）を読み込む。02:25 に Base 115・Arbitrum 126・Polygon 65 人。
- liq_flash_l2・liq_morpho_base の rpc() は接続切れを 1 回だけやり直す。
- 健康診断（tools/live_health.py）を 1 分ごと（tools/live_now.py）に。blind・no_seed・stale・stalled（ブロックが進まない＝RPC の詰まり）・rpc_errors（2% 超）・outdated・exec_skip・relay_down・quota_low（live の提供元の月の枠 15% 未満）・live_denied。
- 通知係（tools/notify_live.py、qd-notify）が健康診断の問題を Slack に送る（2 分続いたら「要対応」、消えたら「解決」）。
- wiki の取り込みは `git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki`。

## 過去の同じ型（notes/problems.md）
P6（中継の容量切れ）・P18（接続失敗を通常の判定と混ぜる）・P50（中継の再起動中の接続拒否を「ルート無し」と覚える）。共通点は「一時的な RPC の失敗が、数字に出ているのに誰も見ない」。→ 健康診断を毎分・通知まで自動にした。

## 次に見る数字
- 健康診断の problems（0 件が続くこと）、liq_flash_l2 の seeded_from_dryrun・watching、Morpho の errors / blocks（4% → 1% 未満）。
- 中継の alchemy_base（Base の live の主力）の月の枠の残り 64.7%（02:15）。減り方次第で quota_low が出る → 有料 RPC かキー付き提供元の追加をオーナー判断に。
