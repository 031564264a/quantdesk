# メタ日報 2026-12-20 04:00 JST

前回のメタ：12-19 23:55。対象はその後の main 32 コミット（faa8ae7b まで。earn/harvest 16・偵察 5・作り手 3・オーナー 3・会話の Opus 3・研究 1・整理 1）。

## 1. コミットの点検
- 戻したもの：なし。
- オーナーの f2f2ff7e（limits.yaml）・d9e88a36／101e355e（bridge_request.json）は本人の変更。101e355e で依頼が 1 つになり JSON として読める（P104 を閉じた）。
- 会話の Opus の 3751f7e6（relay_bridge の少額の守り：割合 90% 未満でも手数料 0.00005 ETH 以下なら送る）・cdfd6219（ai_live の送信履歴）・73e12932（live_now の時間切れ）：ルール違反は見当たらない。
- テスト（Windows、Linux 専用 3 つを除く）：870 passed・134 skipped、終了コード 0（前回 866）。

## 2. 毎日の数字（前回 23:55 → 今回。wiki status/ の 03:23〜03:32 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 03:30） | 利益 0.13・損失 0.25 | 利益 0.154・損失 0.380（ai_live：デプロイ 7・送信 1、利益 0.023） | 損失 +0.13（デプロイ費用） |
| live_health | ok | ok=false（liq_flash_l2 の新チェーン stalled、polygon seed_stale 222 分）→ P106 | 悪化 |
| ai_live の関門 | daily_cap 3・limits_missing 5 | daily_cap 0、deposit_needed 6（avalanche 2・hyperevm 2・bsc 1・残高 $0）、agni 1、止まっている単位 20 | daily_cap 消えた |
| 単位（bots/） | 275（fb_ 38） | 275（fb_ 38） | 0 |
| 流し見 tx_skim | 820 万・82・0.067 | 905 万・82・0.067 | +85 万 |
| 台帳 event_ledger | 33,044・770・flash 386,262 | 33,923・800・429,364（借り手 7,767） | +879・+30・+43,102 |
| u_scout_tx_earners | 311・57・hits 20,000 | 293・83・hits 20,000 | 上限に張り付いたまま |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 148 人・5,036 行・new 0 | 152 人・5,256 行・new 0 | +4 人・+220 行 |
| notes/earners | 4,047 | 4,199 | +152 |
| 中継の断り denied | research 387・paper 10 | research 392・paper 12 | +5（前回の +104 から落ち着いた） |
| 調査専用の単位（runner_ds の research） | 49 | 132 | +83（P100 を閉じた） |
| DefiLlama 調査 | protocol_rows 4,514 | 5,427（TVL の 79.8% を済み） | +913 |
| 本番 liq_flash_l2 | — | polygon 候補 3,026・sim_ok 0・revert 30,650（P60 のまま）、arbitrum 候補 3,741・sim_ok 0、新チェーン 4 つは候補 0 | — |

## 3. RPC での確かめ
- 新しい依頼は無し。ブリッジの結果は wiki status/relay_bridge.txt（optimism 0x8521069da6182f4857f5cb1d1148bf4adff6c2b61ed54dd9a945247c0665bdfe・scroll 0x2cab4969… ともに status 0x1）。それ以外の数字はサーバーが中継で取った status/。

## 4. 問題の台帳・直したこと
- P104 closed：オーナーが依頼を 1 つに直し、送金は実行済み。再発の守りとして deploy/qd-sync.sh に「読めない依頼は実行せず、理由を status/relay_bridge_error.txt に残す」を足した（前：黙って捨てる → 後：wiki に理由が出る。送金の動きは変えていない）。
- P100 closed：research の単位 49→132。
- P106 新規：liq_flash_l2 の新チェーンの stalled（未確認の仮説：11 市場を 1 本で順に回すので 1 周が長い）。live-ops へ。

## 5. あいかわさんとの差
- いちばん差の大きいのは「本番で実際に送れた数」（今は 1 日で送信 1、利益 0.023 ドル）。止めているのは (a) liq_flash_l2 の sim_ok 0（P60）、(b) ai_live の deposit_needed（avalanche・hyperevm・bsc の残高 0。資金の移動はオーナー）。

## 次の一手
- オーナーへ：avalanche・hyperevm・bsc の単位 6 本は残高 $0 で出られない。出すならそれぞれの KMS のアドレスへガス代を（bridge_request.json の次の依頼など）。
- live-ops へ：P106（2 回続く stalled か確かめる）、polygon の seed_stale 222 分。
- builder へ：plausible で dataset のある稼ぎ手からまねる 1 本（前回と同じ）。
- 次のメタ：P106、ai_live の 2 回目以降の送信と損益、P60 の sim_ok。
