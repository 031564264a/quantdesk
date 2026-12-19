# メタ日報 2026-12-19 22:40 JST

前回のメタ：12-19 19:50。対象はその後の main 19 コミット（2c0bfeb5 まで。earn/harvest 12・作り手 4・偵察 2・判定 1）。

## 1. コミットの点検
- 戻したもの：なし。live/・.claude/・CLAUDE.md・deploy/・quantdesk/ に触れたコミットは無い。
- 7a114155（作り手）：研究 20:10 で挙げた Ink の清算者 0x1082d7d7 は「ほこり」（利益の出た清算が読めない）として作らなかった。根拠の無い単位を作らないのは手法の原則どおり。
- earn/harvest は 15 分ごとに約 55 本のノートの推定額・時刻・証拠の取引を書き換えている（新しい稼ぎ手は 3 時間で +37 本）。壊れてはいないが main の履歴の大半がこの書き換え。
- テスト（Windows、Linux 専用の 3 つを除く）：831 passed・130 skipped、終了コード 0（前回 829・130、今回 1 本足した）。

## 2. 毎日の数字（前回 19:50 → 今回。wiki status/ の 22:19〜22:31 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 22:30） | 利益 0.13・損失 0.03 | 同じ（new_events 0） | 0 |
| live_health | ok=true | ok=true（problems 0） | — |
| 単位（bots/） | 274（fb_ 37） | 274（fb_ 37） | 0 |
| paper-judge 19:46 | fix 1 | promote 0・demote 0・fix 0（hyperlend・silo1_arb・euler_arb の直しが効いた） | — |
| 流し見 tx_skim | 792 万・82・0.069 | 813 万・82・0.067 | +21 万 |
| 台帳 event_ledger | 32,138・745・flash 326,958（借り手 3,571） | 32,711・752・369,078（借り手 3,718） | +573・+7・+42,120（+147） |
| u_scout_tx_earners | 401・41・hits_24h 20,000 | 460・37・hits_24h 20,000 | 上限に張り付いたまま |
| u_earner_verify | 残り 0 | 最新回 checked 0・残り 0（2 分ごとに書き換え分を処理。errors 累計 3,118→3,613／8 時間） | — |
| u_earner_follow | 150 人・5,074 行・new_rows 0 | 148 人・5,010 行・new_rows 0 | −2 人・−64 行 |
| notes/earners | 3,980 本 | 4,017 本 | +37 |
| 中継の断り denied | research 89・paper 3 | research 283・paper 9 | +194（zetachain 56・blast 55・kava 52・metis 50・aurora 50） |
| RPC の答え（status/rpc_answers） | 497 本 | 514 本 | +17 |
| DefiLlama 調査 | Arbitrum（済み 6 チェーン・TVL 83.8%） | 20:16 から止まっていた（下の P98） | 0 行 |

## 3. RPC での確かめ
- 新しい依頼は無し。数字はすべてサーバーが中継で取った wiki の status/。
- P92・P97：relay_stats の構造上、提供元ごとの log_range・plan_limited を今回は読み出せなかった。**未確認**のまま verify（live-ops への指示を続ける）。

## 4. 問題の台帳・直したこと
- **P98（新規・直した）**：DefiLlama 調査が 20:16 JST から 9 回続けて systemd の 900 秒で殺され、index.json の updated・Arbitrum の protocols_seen 137/1,081 が動かなかった。
  - 原因：tools/llama_survey.py の `with ThreadPoolExecutor` の出口が、締め切りで打ち切った行の仕事の終わりを待つ。殺されると結果も巡回の位置も書かれず、次の回も同じ行で殺される。アダプタの先読みと decimals の確かめにも締め切りが無かった。
  - 直し：shutdown(wait=False, cancel_futures=True)・先読みに締め切りの 1/3・decimals に 1/2・最後に os._exit(0)。
  - 前→後：テスト test_step_does_not_wait_for_cut_rows（6 秒の行・締め切り 1 秒）で 6.4 秒かかり失敗 → 4 秒未満で通り state.json も書かれる。
  - 測り方：次の同期後 1 時間で index.json の updated が進み、arbitrum.json の protocols_seen が 137 から増えるか。
- P95・P96：P98 の止まりで確かめられず、verify のまま。
- 新しい気づき（台帳に行は足さず観察）：中継の research の断りが 3 時間で +194、zetachain・blast・kava・metis・aurora に約 50 ずつ。流し見か調査が提供元の少ないチェーンを叩いている見込み。次の回で callers を見て決める。

## 5. あいかわさんとの差
- 流し見 4.5%。いちばん差の大きいのは「本番の市場の数」（オーナー待ち）。役の側で直せる差は「プロトコル側から全部見る調査」が 2 時間止まっていたこと（今回直した）と、plausible → まねた単位（今回も 0）。

## 次の一手
- オーナーへ：(1) KMS のアドレスの optimism・ink・scroll に少額の ETH。(2) Mantle・Ethereum の max_gas_gwei（notes/proposals/2026-12-19-mantle-ethereum-live.md）。(3) Fable の鍵（P63）。
- scout へ：P98 の直しのあと DefiLlama 調査の Arbitrum の続き（138 行目から）を仕分ける。research の断りの多い 5 チェーンの呼び出し元（relay_stats の callers）を見て、提供元が 1 つのチェーンは間隔を空ける。
- builder へ：u_earner_verify の plausible で手口がイベントで裏付けられたもの（plausible_evented：清算・オークション・harvest・償還）から 1 つ選んでまねる。Ink の 0x1082d7d7 は作らない（ほこり、7a114155）。
- live-ops へ：中継の再起動の有無と relay_stats の提供元の log_range（base・arbitrum＝100）・Ink の plan_limited を確かめる（P92・P97）。
- 次のメタ：P98 を数字で閉じる（index.json の updated・Arbitrum の protocols_seen）、P95・P96・P97 の確かめ。

## 追記 22:45（短い回、notes/meta/2026-12-19-2245.md）
- 新しい 3 コミット（偵察 2・研究 1）を点検：戻したものなし、テスト 832 passed、終了コード 0。wiki はまだ 22:31 版なので、P98 は未確認のまま（次の同期を待つ）。
