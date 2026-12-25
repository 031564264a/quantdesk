# 共有の実行契約：デプロイを「bot ごと」から「チェーンごとに 1 回」へ（2026-12-24 19:00、会話の Claude）
オーナー指示：「『1市場＝1 bot＝1契約』じゃなくていいですよ。私が許可します。複数掛け持つようにしてください。速度に影響でますか？2 で」
## 仮説
本番の損の 94% はデプロイ代（12-23：55 回 8.48 ドル、1 回 平均 0.17 ドル）。bot ごとに契約を置くのをやめ、チェーンごとに汎用の契約を 1 つ置けば、2 本目からの費用は 0 になる。
## 作ったもの
- `live/shared/Executor.sol`（SharedExecutor）：run(手順, 利益のトークン, 最低利益, 残りを送るトークン)。owner だけ・利益が増えなければ取り消し・呼び返しは名指しした相手だけ・お金を残さない。呼び返し 12 個（Aave・Morpho・Balancer・ERC-3156・Uniswap v3 型・v2 型）。
- `live/ai_live.py`：live.yaml に `shared: executor` と書いた単位は、共有の契約を使う。チェーンに無ければ 1 回だけ置き（`live/ai_shared.json`）、あればつなぐだけ（費用 0）。共有の契約が未審査（ai_reviewed.json の `_shared_executor` に今の版の sha256 が無い）なら置かない・送らない。
- 使い方 `live/shared/README.md`、稼ぎ手・判定役の手順、CLAUDE.md。
## 測定
| 指標 | 前 | 後 |
|---|---|---|
| 新しい bot 1 本のデプロイ代 | 平均 0.17 ドル（12-23 の実測） | チェーンごとに最初の 1 回だけ。2 本目から 0（仕組みの上。本番では未測定） |
| 最初の機会 | 置くのを待つので逃す | 共有の契約があるチェーンでは、つないだ時点で送れる |
| 送る速さ | — | 送る係の道は同じ（番地を引くだけ）。取引 1 本のガスは、手順を読む分だけ少し増える（未測定） |
| テスト | — | forge 9 本（利益は owner へ・赤字は取り消し・最低利益 0 は不可・owner 以外は不可・知らない相手の呼び返しは不可・残りの掃き出し）、pytest 9 本、全テスト ALL OK（336 files） |
## 結論・残り
- **まだ本番では動かない**：判定役の審査（`_shared_executor`）を待つ。作った役（この会話）は載せない。
- もう置いた 40 本あまりの契約は移さない（置き直す費用は無い。新しい単位から使う）。
- 1 つの契約に寄せるので、契約に誤りがあると使っている全部の bot が止まる。守り：変えるたびに審査、失うのは 1 回のガス代まで。
- 表に無い呼び返し（Silo・Dolomite・Uniswap v4 など）が要る市場は、今までどおり自分の契約。

# 追記（12-24 20:10）審査済みの共有の単位は、プラスを待たずに置く
オーナー指示：「審査が通ったら、paper で利益が出なくてもデプロイしてください」。live/ai_live.py の deploy：審査済み（ai_reviewed.json）の shared: executor の単位は plus_seen を待たない。未審査・自分の契約を持つ単位は前のまま。
- 費用の見込み（未測定）：共有の契約は実行後 6,180 バイト、置くのに約 150 万ガス。L2 は 1 回 数セント〜0.3 ドル、Ethereum は 1 gwei で約 0.0015 ETH。チェーンごとに 1 回だけ。
- テスト：tests/test_shared_executor_1224.py に 1 本足した（審査済みはプラス無しで置く、未審査は待つ）。

## 12-25 10:20 追記：Robinhood の審査済みの 2 単位が置けなかった原因（中継の設定）
- 症状：status/ai_live.json で fb_liq_aavefork_kaskad_robinhood・fb_liq_aavefork_zona_robinhood が「no capacity for lane live」。
- 原因：robinhood の公開の口は 1 つだけで、config/agentdesk.yaml に paper・research だけで書いてあった。公開の口の一覧からの自動の追加（live つき）は、同じ URL なので飛ばされ、live の口が 0 だった。
- 直し：robinhood_pub0 に live を足した（前：live の口 0 → 後：1）。毎秒 2 回の枠は変えていない。
- 次に見る数字：status/ai_live.json のこの 2 単位が、置かれるか deposit_needed に変わるか。relay_stats の denied の live:robinhood（10:04 は 34）が増えないか。
