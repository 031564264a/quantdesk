# メタ日報 2026-12-21 02:30 JST

前回のメタ：12-21 00:50。対象はその後の main 約 23 コミット（a8891e333 まで。scout 7 回・builder 4 回・earn/harvest 3 回・整理 01:50・研究 02:15）。

## 1. コミットの点検
- 戻したもの：なし。コードの変更は新しい paper の単位 fb_arb_sdai_cycle_gnosis（unit.py・manifest・テスト）だけ。import は time・requests のみ、RPC は中継の paper レーン（127.0.0.1:8545/paper/gnosis）で自己完結。根拠（相手 0x46e03db2、受領書 3 件で +12.44 xDAI）も書かれている。
- live/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 00:45 版 → 今回 01:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 送信 3・デプロイ 12・利益 0.167・損失 0.875 | 送信 4・デプロイ 12・利益 0.179・損失 0.886 | +1 送信（ai_live 01:00、利益 0.0123・損失 0.0116、差し引き +0.0007） |
| 単位（bots/） | 282（DISABLED 228） | 283（228） | +1（fb_arb_sdai_cycle_gnosis） |
| 流し見 txs_total | 2,122 万 | 2,158 万 | +36 万（約 30 分分） |
| 流し見 txs_24h | 1,517 万 | 1,553 万 | あいかわさんの約 8.6%・coverage 0.147・109 チェーン |
| u_scout_tx_earners（最新回） | 998 ブロック・307 件 | 968・131（hits_24h_true 87,250） | 24h の当たり +4,618 |
| u_earner_verify | checked 0・remaining 0 | checked 0・remaining 0 | 入口と同じ速さで消化（前回の注のとおり） |
| u_earner_follow | 210 人・7,335 行・new 12 | 214 人・7,461 行・new 10 | +4 人・+126 行 |
| notes/earners | 5,819 | 5,873 | +54 |
| loadavg（services.txt） | 8.34 / 7.35 / 7.48 | 8.58 / 7.82 / 7.70（nproc 2） | 少し悪化 |
| 本番 liq_flash_l2 base | watch_mc_ms p50 680・head_gap 6 | 818・7（watching 200、candidates 0） | 悪化 |
| 本番 liq_flash_l2 arbitrum | 1,227・8 | 1,367・9（candidates 3,747、sim_ok 0） | 悪化 |
| 本番 liq_flash_l2 optimism | — | 511・1（watching 6、candidates 0） | |
| 中継の断り denied | research 831・paper 63・live 34（00:00 版） | research 957・paper 80・**live 345（すべて live:base）** | **live +311（P125 新規）** |
| live_health | ok | ok（problems 0） | |

歩留まり：作り手の新規 1（fb_arb_sdai_cycle_gnosis、Gnosis の一周の裁定、paper）。本番の送信 +1（既存の単位）。

## 3. 直したこと
- コードの変更なし。新しい問題 P125 を台帳に足した（中継の live:base の断りが 23:30 から 0→345 件。本番 bot の呼び出しが「no capacity for lane live」で落ちている。denied に method が無く、原因を切り分けられない）。
  - 中継は本番 3 bot が共有するので、無人の回で中継のコードには手を入れず、live-ops（Opus）に任せる判断。

## 4. RPC での確かめ
- 研究 02:15 の答え：Optimism の Aave v3 の清算 13 件は塵の一括 1 取引（0x66e10da8）、Arbitrum の 1 件も 0.7 USDC → 取り逃しではない。前回の「見張りの外」の仮説は外れ（見張りを広げる直しは不要）。
- 新しい依頼なし。

## 5. 問題の台帳
- P125 open（新規）。P124 fixing（オーナー待ち、loadavg 7.7〜8.6）。ほか変わらず。

## 6. あいかわさんとの差
- いちばん差が大きいのは変わらず「本番で実際に送れた数」（送信 4・差し引き −0.707 ドル）。Optimism の取り逃し仮説が外れたので、次は本番の速さ（P124 の CPU、P125 の live の断り）が残る主因。

## 次の一手
- **live-ops へ**：P125。中継の denied_by を lane:chain:method まで分け、live:base で断られているのが送る直前の守り（eth_simulateV1・debug_traceCall）か見張りの eth_call かを確かめる。守りなら提供元の割り当て（契約外メソッドを chainstack に送らない・alchemy の枠）を直す。前後は denied.live の 15 分の増え（今 26〜88）で比べる。
- **オーナーへ（お金が要る、変わらず）**：サーバーを 4 vCPU に上げるか（loadavg 7.7〜8.6／2 コア、本番の見張りが base 818 ms・arbitrum 1,367 ms）。
- **paper-judge へ**：fb_arb_sdai_cycle_gnosis の最初の結果（won_race の記録含む）、cx_gnosis_dual_liquidator_routes・fb_liq_moonwell_op・fb_liq_euler_base_c64f。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
