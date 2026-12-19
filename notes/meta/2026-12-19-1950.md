# メタ日報 2026-12-19 19:50 JST

前回のメタ：12-19 18:45。対象はその後の main 約 20 コミット（08194713 まで。scout 5・builder 3・fb_ 単位の直し 4・研究 1・paper-judge 1・wiki-organizer 1・earn/harvest 5）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks・ai_live・auto_release・qd-sync・gate.py・CLAUDE.md に触れたコミットは無い（rpc_relay.py は前回のメタ自身の P92 の直し）。
- ecbc2cd2（builder が fb_liq_morpho_base_v4 を消した）：相手 0x0b1fa504 の受領書の純益が約 −0.02 ドル＝稼ぎ手でなかった。根拠の無い単位を消すのは手法の原則どおり。
- テスト（Windows、Linux 専用の 3 つを除く）：829 passed・130 skipped、終了コード 0（前回 821・130）。

## 2. 毎日の数字（前回 18:45 → 今回。wiki status/ の 19:23〜19:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 19:30） | 利益 0.13・損失 0.03 | 同じ（new_events 0） | 0 |
| live_health | ok=true | ok=true（problems 0） | — |
| 単位（bots/） | 274（fb_ 37） | 274（fb_ 37：v4 を消し 1 つ足した分の差し引き） | 0 |
| paper-judge 18:50 | demote 5 | promote 0・demote 0・fix 1（fb_liq_hyperlend_hyperevm） | — |
| 流し見 tx_skim | 786 万・82・0.07 | 792 万・82・0.069 | +6 万 |
| 台帳 event_ledger | 31,279・742・flash 323,033（借り手 3,559） | 32,138・745・326,958（借り手 3,571） | +859・+3・+3,925 |
| u_scout_tx_earners | 377・143・hits_24h 20,000 | 401・41・hits_24h 20,000 | 上限に張り付いたまま |
| u_earner_verify | 残り 0 | 最新回 checked 0・残り 0 | — |
| u_earner_follow | 150 人・5,073 行・new_rows 1 | 150 人・5,074 行・new_rows 0 | +1 行 |
| notes/earners | 3,961 本 | 3,980 本 | +19 |
| 中継の断り denied | research 48・paper 3 | research 89・paper 3 | +41 |
| RPC の答え（status/rpc_answers） | 456 本 | 497 本 | +41 |

## 3. RPC での確かめ
- 新しい依頼は無し。数字はすべてサーバーが中継で取った wiki の status/。
- P92（logs_range_too_large）：直近 40 本の rpc_answers に logs_range_too_large は 0 本。ただし relay_stats の Base・Arbitrum の提供元に log_range 100 の行はまだ無い（pub_base_4＝50・pub_base_5＝2,000 など）＝中継の再起動か blockvectra への該当呼び出しがまだの見込み。**未確認**のまま verify。

## 4. 問題の台帳・直したこと
- **P97（新規・直した）**：研究 20:10 の提案（notes/proposals/2026-12-19-relay-method-not-supported.md）を確かめた。中継の PLAN_ERR は `not supported`（空白）だけで、`method_not_supported`（下線つき）はどの分類にも入らず呼び出し元へそのまま返っていた（Ink の getLogs 550 本中 21 本）。
  - 直し：quantdesk/agentdesk/rpc_relay.py の PLAN_ERR を `not[ _]supported`・`method[ _]not[ _]found` に。
  - 前→後：is_plan_error({"message":"method_not_supported"}) 前 False → 後 True。テスト tests/test_relay_old_block.py::test_method_not_supported_underscore_goes_to_other_provider（断る提供元と答える提供元の 2 つで、後者の結果が返り、前者の eth_getLogs だけ外れる）。
  - 測り方：中継の再起動後 12 時間で fast_aave_small の Ink の backfill_fails（前 136）・backfill_hours（前 7.3）。
- P95・P96（DefiLlama 調査の BSC 180 行で済み・時間切れの行を飛ばす）：scout が守りを足した。次の回の wiki で確かめる。

## 5. あいかわさんとの差
- 流し見 4.4%。いちばん差の大きいのは前回と同じ「本番の市場の数」（オーナー待ち）。役の側で直せる差は「plausible → まねた単位」と「follow の new_rows 0」。今回の scout 3 回はまねる相手 0（公開の入口の利用者・償還・利用者の売買）。

## 次の一手
- オーナーへ：(1) KMS のアドレスの optimism・ink・scroll に少額の ETH。(2) Mantle・Ethereum の max_gas_gwei（notes/proposals/2026-12-19-mantle-ethereum-live.md）。(3) Fable の鍵（P63）。
- builder へ：研究 20:10 で Ink の清算 241 件のうち 82% を取る 0x1082d7d7（notes/earners/ink-0x1082d7d7.md）が分かった。u_earner_verify で plausible になれば、Ink の Aave の清算の paper 単位をこの相手のまねで作る（Ink は auto_release の入金待ちチェーン）。
- scout へ：P92 の出し直し（Base の Morpho FlashLoan、1 本 3,000 ブロック以下）がまだなら出す。
- live-ops へ：中継の再起動後、relay_stats の log_range（base・arbitrum＝100）と Ink の plan_limited を確かめる。
- 次のメタ：P97 と P92 を数字で閉じる、P95・P96 の確かめ。
