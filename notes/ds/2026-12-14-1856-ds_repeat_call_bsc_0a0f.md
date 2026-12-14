# ds_repeat_call_bsc_0a0f（DeepSeek 作り手、2026-12-14 18:56 JST、fix_unit）

## なぜ
判定役（18:20）の DeepSeek への指示は「BSC の getLogs は直近 250 ブロックまでなので走査を 200 ブロック以内に分ける」だが、名指しされた ds_copy_call_bsc は直したばかりでこの回は選べない。同じ制限で logs 0・txs_checked 0 のまま止まっている本単位に同じ直しを当て、本物と確認済みの稼ぎ手 0x0a0f9f7b の純益を実測できるようにする。

## まねる相手（根拠）
notes/earners/bsc-0x0a0f9f7b.md（u_earner_follow: plausible・12/12 件が価格付き・合計 +1.46 ドル・中央値 +0.0348 ドル・プラス率 91.7%）、送信者 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126、呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2（selector 0x0dac3134）、証拠 tx 0xe6d8ba1c2637a826b8d6e12ab27a7b4482820bd68527b573c5af769d43a49838

## 試運転の結果
```
{"chain": "bsc", "earner": "0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126", "targets": ["0x278d858f05b94576c1e6f73285886876ff6ef8d2"], "head": 139277488, "range": [139276288, 139277488], "chunk_size": 200, "chunks_ok": 7, "logs": 0, "txs_seen": 0, "txs_checked": 0, "priced": 0, "excluded": {}, "native_price_usd": 443.6639314825639, "races": [], "won": 0, "lost": 0, "unknown": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sec": 1.08}

```

# ds_repeat_call_bsc_0a0f の直し（BSC の getLogs を 200 ブロックずつに）2026-12-14 19:05 JST

## 何を直したか
判定 2026-12-14 18:20 の DeepSeek への指示は「ds_copy_call_bsc は getLogs が BSC の直近 250 ブロック制限で失敗（txs_checked 0、4 回）。走査を 1 回 200 ブロック以内に分ける」。ただし ds_copy_call_bsc は直したばかりでこの回は選べない（弾かれる）。同じ制限で **logs 0・txs_checked 0・errors 累計 1** のまま止まっていた本単位（同じ BSC・同じ getLogs の使い方）に、同じ直しを当てた。

- 変更前：1 回 600 ブロックを一括で eth_getLogs → BSC は 250 ブロックまでなので毎回失敗（logs 0）。稼ぎ手 0x0a0f9f7b を 1 件も測れていない。
- 変更後：200 ブロックずつ最大 10 分割（1 回で最大 2,000 ブロック≒1.7 時間）＋ `cursor` で前回の続きから前進（遅れたら `skipped_blocks` に記録して飛ばす）。加えて直近 5 ブロックを全取引で走査（対象コントラクトがイベントを出さない場合の保険）。数えた tx は `done` に残して二重計上しない。

## 仮説
BSC の走査が 0 件だったのは「イベントが無い」からではなく「範囲が広すぎて getLogs が失敗していた」から。200 ブロックに割れば、本物と確認済みの稼ぎ手（notes/earners/bsc-0x0a0f9f7b.md：u_earner_follow で plausible・価格付き 12/12・合計 +1.46 ドル・中央値 +0.0348 ドル・プラス率 91.7%）の取引が拾え、receipt の ERC20 純増 × 実価格 − 実測ガス で純益が実測できる。

## 測り方
- 純益 = 稼ぎ手宛の ERC20 増（api.llama.fi の実価格・小数桁）− 稼ぎ手からの ERC20 減 − tx.value − gasUsed×effectiveGasPrice×BNB 実価格。
- 速さ：`detect_block`（この回が見た head）と `winner_block`（取引のブロック）の差。lag 0 → won、lag 1 → unknown、lag 2 以上 → lost。後追いで見つける限り lost になるはずで、それは「まねても間に合わない」という数字になる。

## 前後で比べる指標（24 時間後に確定）
| 指標 | 前 | 後の目標 |
|---|---|---|
| logs / 回 | 0 | 24 時間合計で 1 以上 |
| txs_checked / 回 | 0 | 24 時間合計で 1 以上 |
| priced（価格付きで純益を出せた件数） | 0 | 1 以上 |
| net_usd / 件 | 未測定 | 正なら「まねる根拠」を維持、全件マイナスなら根拠を取り下げる |
| errors / 回 | 累計 1 | 2 未満 |
| 速さ（won/unknown/lost） | 記録なし | 記録が出る（後追いなら lost が大半になる見込み） |

## 結論の見込み
- うまくいけば logs > 0・priced ≥ 1 になり、bsc-0x0a0f9f7b の「+1.5〜+2.8 ドル/件」という検証値をこの単位の実測で裏づけられる。1A（同じ取引の eth_call で 1 回でもプラス）の判定材料にもなる。
- 失敗する形は 2 つ：(a) 200 ブロックに割っても中継が断る（errors が毎回 3 以上）、(b) 対象コントラクトがイベントを出さず logs 0 のまま（全取引走査でも拾えない）。どちらも 24 時間の数字で判定し、次の回に他の BSC 単位（ds_repeat_call_bsc_9f84 等）へ同じ直しを広げるか、この手口を諦めるかを決める。

## 注意（守ったこと）
署名・送金・鍵・ファイル操作なし。読むのは中継の paper/bsc と api.llama.fi の価格だけ。割り込み（サンドイッチ・フロントラン）はしない（稼ぎ手の取引を後から測るだけ）。

