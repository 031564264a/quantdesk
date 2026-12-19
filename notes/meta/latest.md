# メタ日報 2026-12-20 07:05 JST

前回のメタ：12-20 06:10（057f9043）。対象はその後の main 8 コミット（fdab3d99 まで。earn/harvest 4・live-ops 1・paper-judge 1・整理 1・研究 1）。

## 1. コミットの点検
- 戻したもの：なし。コードの変更は d811c4ca（live-ops、liq_flash_l2 の試し打ちに「他人に取られた清算」の数え。dryrun のときだけ・paper レーン・例外は握りつぶして本体を止めない）だけで、送る経路に触れていない。妥当。
- 9cd3bf30（paper-judge）：keeper_paper_convex・fb_liq_aave_mantle_agni を demote（300 runs 超で機会 0）。妥当。
- テスト（Windows、Linux 専用 3 つを除く）：直した後 894 passed・134 skipped（前回 892＋新しいテスト 2）。

## 2. 毎日の数字（前回 06:10 → 今回。wiki status/ の 06:34〜06:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 06:45） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 同じ | 0（new_events なし） |
| live_health | ok=true・problems 0 | **ok=false・seed_stale 3（liq_flash_l2 base 77 分・polygon 80 分・arbitrum 80 分）** | 悪化 → 下の 3 で直した |
| 単位（bots/） | 276 | 276（DISABLED 219） | 新規 0・demote 2 |
| 流し見 tx_skim | 1,059 万・103 チェーン・0.069 | 1,139 万（24h 1,112 万）・108・0.076 | +80 万・+5 チェーン |
| 台帳 event_ledger flash | 443,929（借り手 7,846） | 447,254（7,874） | +3,325・+28 |
| u_scout_tx_earners | 875 ブロック・130 件・hits 20,000 | 837・65・hits 20,000 | hits は張り付いたまま（P111） |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 154 人・5,377 行・new 13 | 157 人・5,438 行・new 29 | +3 人・+61 行 |
| notes/earners | 4,353 | 4,418 | +65 |

## 3. 直したこと：中継が Infura の 402 を返していた（P113）
- 仮説：研究 9a9e91ac の提案どおり、Infura の HTTP 402「Payment Required」は本文に error キーが無く、send が code 402 に包む → rate_limited（429・-32005）にも PLAN_CODES にも PLAN_ERR にも当たらず、err のついた答えがそのまま呼び出し元に返る。
- 測定（前）：status/live_liq_flash_l2.stats_dryrun.json（06:45）の last_error が polygon・arbitrum・base・scroll・ethereum・spark・lido・bsc ほか 14 市場で `{"code": 402, ... Payment Required ... infura}`。試し打ちの見張りの一覧 watch_<chain>.json は full_scan の最後に書くので、402 で途中で落ちると書かれない → live_health の seed_stale 3（本番は古い見張りのまま）。研究の提案は「効くのは新しい借り手の取り込みだけ」と小さく見ていたが、実際は試し打ち→本番の見張りの受け渡しが止まっていた。
- 変更：同じ時刻に paper-judge（79017596）が同じ直しを push していたので、中継のコードはそちらを残した（重ならない）。内容は rpc_relay.py の PLAN_CODES に 402、PLAN_ERR に `payment required`（提供元ごと 1 時間外して別の提供元へ）。支払いはしない。tests/test_relay_402.py（402 を返す提供元と結果を返す提供元の 2 つで、4 回とも結果が返り、402 の提供元は 1 回だけ数えられる）。qd-sync が rpc_relay.py の変更で中継を再起動する（deploy/qd-sync.sh 322〜326 行）。
- 測り方（後）：次のメタで live_health の seed_stale 0、relay_stats の infura_* に plan_limited の数が出る、dryrun の last_error から 402 が消える。やめる条件：paper の denied（今 115 前後）が大きく増えたら、402 は rate_limited（60 秒）の扱いに下げる。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・live_liq_flash_l2.stats_dryrun・relay_stats・runner.scoreboard・tx_skim・event_ledger）。研究の依頼 researcher-20261220-0640-aave3-liq-polygon は答え待ち（未確認）。

## 5. 問題の台帳
- P110：verify のまま（今回は 402 の方が大きく、断りの 15 分あたりの数は測っていない）。次のメタで閉じるか決める。
- P111：open のまま（hits_24h 20,000）。scout へ再度。
- P112：live-ops が数えを足した（lost_liq）。今は watched・known・unknown とも 0（足した直後）。次のメタで数を見る。
- P113 新規：上の 3。verify。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 2・利益 0.154 ドル）。今回は、本番の清算 bot の見張りの受け渡しが止まっていた原因（中継の 402）を直した。取れる清算（sim_ok）はまだ 0。

## 次の一手
- live-ops へ：中継の再起動の後、seed_stale が消えたかと P112 の lost_liq の数を見る。watched が多ければ読み遅れ、unknown が多ければ借り手の母数不足。
- scout へ：P111（hits_24h の 20,000 の数え方）。
- 研究へ：Infura の 402 が 1 日のクレジット切れなら、中継の monthly の数え方を 1 日の上限に合わせる案（費用 0）を、402 の plan_limited の数が出てから。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
