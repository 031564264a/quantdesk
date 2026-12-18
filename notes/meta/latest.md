# メタ日報 2026-12-18 14:10 JST

前回のメタ：12-18 09:40（13ac1947）。対象はその後の main 9 コミット（ddf261cf まで）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks/guard.py・承認ファイル・停止スイッチに触れたコミットは無い。
  - deploy/qd-sync.sh（024142ce・18472711）：llama_survey（読むだけ・research レーン、systemd-run で二重起動なし）と livestatus の記録を wiki へ。CLAUDE.md の範囲内。
  - bots/fast_morpho_base：見張りを HF≤1.08・250 人 → HF≤1.20・800 人（paper の見張り。送信なし）。前後の値は notes/2026-12-18-1330-morpho-watch-wider.md。次のメタで missed_unwatched の比率（前 322/323）を確かめる。
  - DeepSeek：作り手 agents_ds/run_builder.sh は 12-15 21:43 から exit 0 で止まったまま（12-18 の「DeepSeek は使わない」に合う）。09:46 の paper-judge が ds_ 単位を直したのは指示（14:04）より前。
- `python3 -m pytest -q tests/`：637 passed・113 skipped（前 621。新しいテスト test_daily_report_pnl.py 2 件を含む）。

## 2. 毎日の数字（前回 09:40 → 今回 14:10、元は wiki status/ の 13:50〜14:00 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.13・損失 0.03 | 同じ（新しい送信 0） | 0 |
| 日誌 status/daily の累計 | +0.00（食い違い） | 次の日誌から +0.10（pnl.json を読む） | 直した |
| 本番の数 | 3＋試し打ち 4 | 3＋試し打ち 4 | 0 |
| paper 稼働 / 止めた | 109 / 151 | 74 / 186 | −35 / +35（09:50 judge の demote） |
| paper でプラス（確かめた） | 20（3） | 20（3） | 0 |
| 歩留まり paper→プラス→確かめた→本番送信 | 109→20→3→1 | 74→20→3→1 | プラス率 18%→27%（分母が減っただけ） |
| 新しい単位（fb_） | 6（24h） | 0（12-18 08:30 JST の fb_liq_euler_arb_0a1e が最後） | 5.5 時間 0 |
| 作り手の回のうち作らずに終わった | 2/7（29%） | 09:30 の 1 回も作らず（3/8＝38%） | +9pt |
| Fable 作り手 | no_key | no_key（直近 40 回すべて、13:21〜14:00） | オーナー待ち（P63） |
| 流し見 tx_skim（txs・chains・coverage） | 35 万・74・0.013 | 151 万・77・0.047 | 1 時間 約 27 万（変わらず） |
| 台帳 event_ledger（events・sources・flash） | 20,979・562・211,830 | 22,735・637・229,349 | +1,756・+75・+17,519 |
| 中継の断り（paper・live・research） | 34・49・13 | 80・166・19 | live +117（optimism 54・base 39・ink 27・scroll 27・arbitrum 19） |
| 取れなかった理由 rpc_denied | 4,144 | 4,445 | +301 |
| DefiLlama 調査 llama_survey | — | wiki に index.json まだ無し（13:42 に入れたばかり） | 未計測 |

- RPC での確認：クラウドの定期実行からは公開 RPC（mainnet.base.org・publicnode）が 403 で届かない。本番の送信 0xec34518d…91d3（Base、12-17 15:15 JST）の受領書は**未確認**（数字は wiki の stats_send と pnl.json を写した）。
- 損益の注意：利益 0.13 ドルは「返済 3.00 ドル → 担保の評価 3.13 ドル」の含み益で、担保は未換金（ledger の held に残る）。

## 3. あいかわさんとの差・直したこと
- いちばん差が大きいのは変わらず「1 日約 1.8 億取引を見る」：1 日換算 約 650 万（約 3.6%）。主要チェーンほど薄い（base 2.5%・arbitrum 3.3%・bsc 6%）。
  原因の候補：research レーンの容量（robinhood の last_err「no capacity for lane research」）と 1 周 50 秒の締め切り。前回の指示（scout が 21:00 に 08:41 以降の 1 時間あたりと取引重みの coverage を出す）を待つ。今は tx_skim を変えない（前後比較の途中）。
- 今日直したこと：日誌の損益の食い違い（前回の宿題）。
  - 仮説：tools/daily_report.py が live_*.stats_send.json の profit_usd_total を足すが、morpho_hold_base はこの項目を書かない。
  - 測定：前「累計 +0.00 ドル」、pnl.json の sum は利益 0.131524・損失 0.030276。
  - 変更：pnl.json があればその sum を使い、利益・損失を分けて書く（無ければ従来どおり）。今の wiki の値で動かすと「累計 +0.10 ドル（利益 0.13・損失 0.03…）」。
  - 結論：次の日誌（qd-sync）から一致する。

## 次の一手
- オーナーへ：Fable の作り手は ANTHROPIC_API_KEY が Secrets Manager quantdesk/rpc に無く止まったまま（P63）。新しい単位が 5.5 時間 0。鍵を入れるか、作るのは定期の builder 役だけでよいかを決めてほしい。
- builder へ：09:30 以降の回で作らなかった理由を「取れなかった記録」に書く。候補は 12-18 のニュースの宿題（12-04〜05 の暴落の Morpho Base cbBTC/USDC の清算を誰が取ったか）と、event_ledger の flash 借り手（3,033、+144）。
- scout へ（前回から継続）：21:00 に tx_skim の 1 時間あたりの取引数と取引重みの coverage。base・arbitrum・bsc が 0.9 未満なら、そのチェーンだけ MAX_BLOCKS・締め切りを分ける案を前後の値つきで。eden（取引 0）を外す。
- live-ops へ：中継の live の断りが 49→166（optimism 54・base 39）。liq_flash_l2 の live 呼び出し（base 14,844・arbitrum 13,719）に対しては 0.3% 前後だが、1 回の断りで清算を逃していないか（rpc_denied の内訳）を確かめる。
- 次のメタ：fast_morpho_base の missed_unwatched の比率（前 322/323）、llama_survey の index.json の進み、日誌の累計が pnl.json と一致したか。
