# 未解決の問題（改善ループが毎回読み、直し、数字で確かめる台帳）

書き方：1問題1行の表。状態は open → fixing → verify → closed。verify は「直した後の数字」が出るまで閉じない。
同じ問題が直らないまま 3 回続いたら、手を変える（別の原因を疑う）か、オーナーに上げる。

| ID | 問題 | 最も疑う原因 | 打った手（日時） | 確かめる数字（前→目標） | 状態 |
|---|---|---|---|---|---|
| P1 | 利益が 0 のまま（最重要） | 見回り型で遅く、取れる清算は他者が数秒以内に取り、残りもの（不良債権・凍結市場）しか見えない | u_liq_missed で取り逃しを計測（12-14 12:55） | same_block の割合、slow_catchable_net_usd（24h）。判断基準は notes/2026-12-14-1230-why-profit-zero.md | verify |
| P2 | DeepSeek が判定を無視して新規を量産 | プロンプトが「新規を優先」、1時間最大12個 | builder.py の機械的な枠（12-14 12:15、1時間3つ・動く30まで）。直したばかりの単位の再修正も禁止（12:40） | 新規 12→1/時、連続修正 3→0（3回とも rejected、13:20 確認） | closed |
| P3 | Arbitrum の Aave が 413 で見えない | multicall 200件まとめが大きすぎる／（13:20）半分にする条件の「limit」が rate limit にも当たり最小12件まで縮んで1周が終わらない | 断られたら半分にする（12:55）。中継も 413 を別の提供元へ。13:20 大きさのエラーだけで縮める | liq_paper_aave arbitrum の errors（251→266）、updated が新しくなる（13:15 時点で220分前） | fixing |
| P4 | Euler Base の借り手が 3 人 | keyless 提供元が直近1万ブロックしか返さない | 中継が古いブロックのエラーを別の提供元へ回す（12:55） | liq_paper_euler base の n_accounts（3→増える）、backfill_stopped が消える | verify |
| P5 | 稼ぎ手の数字が未検証（11.9万ドルの疑い） | scout が借りた額を利益に数える | u_earner_verify（12:55） | 13:15：checked 10、plausible 2、overstated 1、no_profit 6（11.9万ドルは no_profit で確定）。Optimism は無料提供元が archive を断り unverified | verify |
| P6 | 中継 research レーンの容量切れ | 単位の増えすぎ | P2 の枠 | relay の denied（research 2044）、no capacity の回数 | verify |
| P7 | 清算市場が 46 のまま | メモリ不足で改善ループが追加を見送り | — | 清算市場の数、空きメモリ | open |
| P8 | 反応が遅い（見回りは 60〜300 秒）→ 残りものしか見えない | 見回り型・中継の 2 秒キャッシュ・公開 RPC | fast_morpho_base（Morpho Base、12-14 13:05）と fast_aave_small（Aave v3 小口・4チェーン、13:40。記事どおり大手が取らない小口を狙う）。中継に X-QD-Fresh（キャッシュなし）。見回り型の liq_paper_aave・liq_paper_morpho は比較のため当面残す（fast が上回ったら止める） | since_block_ms_p50（→500 以下）、within_500ms_share（→0.9 以上）、won/tie/lost | fixing（13:20：p50 514ms・500ms以内 48.5%・head_gaps 97%・won/tie/lost 0。無料 RPC では届かない見込み→有料 RPC をオーナー判断に。u_liq_missed 24h 後に決める） |
| P9 | 狙いが記事と逆（清算・裁定に集中、一時的なエッジを拾えない） | 探し方がイベント別・本番の条件が「別々の日に5回」 | u_scout_tx_earners（全取引の流し見）、live-release の条件 1A（12-14 13:10） | earners の plausible 数（0→1以上）、1A を満たす候補（0→1） | verify（13:20：plausible 0→2 達成、1A 候補 0） |
| P10 | 本番の bot が 0 体 | 候補がまだ無い | 1A の候補が出たらその回に live/ を作りオーナーに上げる | 本番申請の数（0→1） | open |
| P11 | fast_aave_small の Optimism が借り手 0・errors 306/307 | 借り手の遡り（過去ログ）を publicnode が archive として断り、毎回例外で止まる | 13:20 遡りが断られたら諦めて新しい分だけで見張る | optimism の errors（306→増えない）、borrowers（0→1以上） | verify |
| P8a | fast_morpho_base が 0.5 秒にわずかに届かない（13:15：since_block p50 514ms・p95 1089ms、0.5 秒以内 48.5%、判断 p50 327ms） | 毎ブロック 223 人分を 3 チャンクで読んでいた | 量と市場の合計は 20 秒ごと、毎ブロックは oracle 価格だけ読んで手元で計算（13:35）。中継の読み出し待ちを 5→3 秒 | since_block p50（514→400 以下）、within_500ms_share（0.485→0.9） | verify |
| P8b | fast_aave_small の見張りが 0 人、Optimism は 306 回連続エラー | Borrow ログ 1 日分では借り手が 23〜122 人。遡りの archive 拒否で毎ループ失敗 | 遡りを 30 日に、失敗しても 10 分に 1 回だけ、Optimism は 500 ブロックずつ（13:35） | borrowers（23→数千）、watching（0→1 以上）、optimism errors（306→増えない） | verify |
