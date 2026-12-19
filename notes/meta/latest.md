# メタ日報 2026-12-19 23:55 JST

前回のメタ：12-19 22:40（追記 22:45）。対象はその後の main 30 コミット（03b8d952 まで。作り手 10・偵察 8・earn/harvest 4・判定 1・live-ops 1・整理 1・オーナー 2・会話の Opus 3）。

## 1. コミットの点検
- 戻したもの：なし。
- オーナーの 3887ece5（limits.yaml：ethereum 0→0.3 gwei・mantle 100 を追加）と 5456faec（bridge_request.json に 2 つ目の依頼）はオーナー本人の変更。
- **5456faec の bridge_request.json が JSON として読めない**（2 つの依頼を並べたため「Extra data: line 5」）。qd-sync.sh:142 は失敗を 2>/dev/null で捨てるので、ethereum・mantle・optimism・scroll・ink への送金依頼は黙って実行されない。資金の移動なので AI は書き換えず、オーナーへ上げた（P101）。
- 会話の Opus の 7e161c23・786663cc・1193966f（オーナー指示 22:50・23:10・「今のお金を使ってよい」に沿う）：ルール違反は見当たらない。
- 「1 日 3 回のデプロイ上限を無くす」（オーナー指示 23:35）は main にまだ無い（ai_live.py:337 の daily_cap が残る）。別の会話の作業中と見て触らない。
- テスト（Windows、Linux 専用の 3 つを除く）：866 passed・134 skipped、終了コード 0（前回 832）。

## 2. 毎日の数字（前回 22:40 → 今回。wiki status/ の 23:23〜23:32 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 23:30） | 利益 0.13・損失 0.03 | 利益 0.13・損失 0.25（ai_live のデプロイ 4 回・送信 0） | 損失 +0.22（デプロイ費用） |
| live_health | ok | ok（problems 0） | — |
| ai_live の関門 | — | daily_cap 3（mantle 2・base 1）・limits_missing 5（avalanche 2・hyperevm 2・bsc 1）・止まっている単位 多数 | — |
| 単位（bots/） | 274（fb_ 37） | 275（fb_ 38） | +1 |
| 流し見 tx_skim | 813 万・82・0.067 | 820 万・82・0.067 | +7 万 |
| 台帳 event_ledger | 32,711・752・flash 369,078 | 33,044・770・386,262（借り手 3,807） | +333・+18・+17,184 |
| u_scout_tx_earners | 460・37・hits 20,000 | 311・57・hits 20,000 | 上限に張り付いたまま |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 148 人・5,010 行・new 0 | 148 人・5,036 行・new 0 | +26 行 |
| notes/earners | 4,017 | 4,047 | +30 |
| 中継の断り denied | research 283・paper 9 | research 387・paper 10 | +104（blast 77・zetachain 75・kava 69・aurora 68・metis 66） |
| RPC の答え | 514 | 548 | +34 |
| 調査専用の単位（runner_ds の research） | 0 | 49 | +49（P100 の目標 100 以上には未達） |
| DefiLlama 調査 | Arbitrum 137/1,081 で停止 | Arbitrum 288/1,081・protocol_rows 4,514 | P98 を閉じた |

## 3. RPC での確かめ
- 新しい依頼は無し。数字はすべてサーバーが中継で取った wiki の status/。

## 4. 問題の台帳・直したこと
- P98 closed：updated 1797678906→1797690498、protocols_seen 137→288、最新回は timeout 無し。problems_closed.md へ移した。
- P101 新規（オーナー待ち）：bridge_request.json の形。
- P99 verify：mantle・base は daily_cap（1 日 3 回）、avalanche・hyperevm・bsc は limits.yaml に無い。前者はオーナー 23:35 の指示の実装待ち、後者はオーナーの limits.yaml 次第。
- P100 verify：research の単位 49（目標 100 以上）。
- 中継の research の断りが 1 時間で +104、同じ 5 チェーン。調査専用の単位 49 本が動き出した時刻と重なる見込み（未確認）。

## 5. あいかわさんとの差
- objective.md の末尾は方針の追記で、比較表は末尾に無い（今回は書き換えず）。いちばん差の大きいのは引き続き「本番の市場の数」。今は daily_cap と limits.yaml に無いチェーンが止めている。

## 次の一手
- オーナーへ：(1) live/bridge_request.json を 2 つ目の依頼 1 つだけにする（P101）。(2) avalanche・hyperevm・bsc を本番に出すなら limits.yaml の max_gas_gwei に足す。
- scout へ：調査専用の単位 49 本の呼び出しが blast・zetachain・kava・aurora・metis の断りを増やしていないか、relay_stats の callers で確かめる。
- builder へ：plausible_evented からまねる 1 本（前回と同じ）。
- 次のメタ：P101 の実行の記録、daily_cap 撤去後の ai_live の deployed、P95・P96 の確かめ。
