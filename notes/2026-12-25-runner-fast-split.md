# 本番の単位の runner を 2 つのプロセスに分けた（2026-12-25、live-ops。オーナー許可「はい」）

原因と前の数字は notes/2026-12-25-server-congestion.md（P227）。変えたのは runner と deploy だけ。送る係・送る前の守り・金額の上限・単位の unit.py は変えていない。

## 形
| サービス | 受け持ち | 成績表 |
|---|---|---|
| qd-runner-fast（組 1） | 組 2 が「受け持つ」と言っていない本番の単位の全部 | scoreboard_fast.json |
| qd-runner-fast2（組 2、runner/fast2.py） | 使うチェーンが全部 `runner/fast_split.json` の chains2 に入る単位 | scoreboard_fast2.json |
| qd-runner-ds | paper。上の 2 つが止まって 180 秒たてば本番の単位も動かす（前と同じ） | scoreboard_ds.json（全部をまとめた 1 枚。送る係と wiki が読むのは今までどおりこれ） |

- chains2 は avalanche・berachain・bsc・celo・flr・hyperevm・kaia-mainnet・mantle・optimism・scroll。11:55〜12:26 の実測の CPU で、組 1 0.27 コア（arbitrum・base・ethereum・linea・polygon ほか）、組 2 0.30 コア。
- 複数チェーンの単位（fb_auction_comet_multi）・知らないチェーンの単位は組 1。
- Polygon は組 1 に置く：本番 bot の follow_v2 が scoreboard_fast.json から見張りの一覧を読むため。

## 二重に動かさない・止めない
- 単位ごとのロック `runner/own/<単位>.lock`（flock）を持つプロセスだけが動かす。取れなければ動かさない。プロセスが死ねば OS が外す。
- 手放すのは、その単位の回が終わってから。成績は `own/<単位>.json` で渡し、状態（借り手・episodes）は今までどおり bots/<単位>/state.json。状態は別名で書いてから置き換える（書きかけで止まっても前の状態が残る）。
- 組 2 が止まる・割り当てが読めない・まだ入っていないときは、組 1 が引き取る。
- 組 2 は、ロックを使わない古い版の runner が動いている間は何も取らない。
- 主ループが 300 秒進まなければ自分で終わり、systemd が入れ直す（ロックを持ったまま固まるのを防ぐ）。
- 急落の警報は 2 つの組で分け合う（3 チェーン・2 単位で数える決まりは同じ）。

## テスト（手元、Windows）
tests/test_runner_split_1225.py。本物の runner を 2〜5 個動かし、全部の回の始まりと終わりを記録して重なりを探す：組 2 が入る前後・片方が落ちた時・再起動の順の入れ替え・新しい単位・割り当ての変更・複数チェーン・割り当ての破損・同じ組が 2 つ・1 つに戻す・コミットごと戻す、で重なり 0 件、止まった単位 0 本、状態の抜け 0 件。
ロックを外した版では、同じテストが重なりを見つけて落ちる。**Linux の flock そのものは手元で動かせず、サーバーの held・waiting で確かめる。**

## 戻し方
1. **1 つに戻す（先にこちら）**：`runner/fast_split.json` の `"groups": 2` を `1` にして push。次の同期（約 3 分）で runner が入れ直り、組 1 が全部を持つ。組 2 は動いたまま何も持たない。
2. 組 2 のサービスも止める：1 の後、`deploy/stopped.txt` に `qd-runner-fast2.service` を足して push。
3. コミットごと戻す：1・2 の後に git revert。直接 revert しても、組 2 は fast_split.json が無くなって約 2 秒で自分で終わり、fast2.py が無いので古い版では起動しない。

## 測定（サーバー）
反映 15:04、サーバーで動き始めたのは 15:1x。前 ＝ 15:00、後 ＝ 15:31 の wiki（どちらも直近 2,000 回）。
| ブロックに気づいてから動かし始めるまで（ms） | 前（1 つ、66 本） | 後 組 1（43 本） | 後 組 2（28 本） |
|---|---|---|---|
| p50 | 1,156 | 183 | 122 |
| p95 | 3,604 | 2,469 | 1,676 |
| p99 | 7,135 | 8,125 | 2,875 |
| 同時に動いているスレッド（busy_avg） | 15.49 | 9.21 | 5.76 |

- held の重なり 0、waiting 0、own_error 空、71 本とも runs が進んだ（減った単位 0）。live_health ok。
- **組 1 の p99 だけは 14% 長い**（戻す線の 2 割には届かない）。原因は未測定。
- 清算を先に取れるようになったかは、この数字では分からない（won_race で見る）。
