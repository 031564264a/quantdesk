# 未解決の問題（改善ループが毎回読み、直し、数字で確かめる台帳）

書き方：1問題1行の表。状態は open → fixing → verify → closed。verify は「直した後の数字」が出るまで閉じない。
同じ問題が直らないまま 3 回続いたら、手を変える（別の原因を疑う）か、オーナーに上げる。

| ID | 問題 | 最も疑う原因 | 打った手（日時） | 確かめる数字（前→目標） | 状態 |
|---|---|---|---|---|---|
| P1 | 利益が 0 のまま（最重要） | 見回り型で遅く、取れる清算は他者が数秒以内に取り、残りもの（不良債権・凍結市場）しか見えない | u_liq_missed で取り逃しを計測（12-14 12:55） | same_block の割合、slow_catchable_net_usd（24h）。判断基準は notes/2026-12-14-1230-why-profit-zero.md | verify |
| P2 | DeepSeek が判定を無視して新規を量産 | プロンプトが「新規を優先」、1時間最大12個 | builder.py の機械的な枠（12-14 12:15、1時間3つ・動く30まで）。直したばかりの単位の再修正も禁止（12:40） | 1時間あたりの新規（12→3以下）、同じ単位の連続修正（3→0） | verify |
| P3 | Arbitrum の Aave が 413 で見えない | multicall 200件まとめが大きすぎる | 断られたら半分にする（12:55）。中継も 413 を別の提供元へ | liq_paper_aave arbitrum の errors（251→増えない） | verify |
| P4 | Euler Base の借り手が 3 人 | keyless 提供元が直近1万ブロックしか返さない | 中継が古いブロックのエラーを別の提供元へ回す（12:55） | liq_paper_euler base の n_accounts（3→増える）、backfill_stopped が消える | verify |
| P5 | 稼ぎ手の数字が未検証（11.9万ドルの疑い） | scout が借りた額を利益に数える | u_earner_verify（12:55） | overstated / plausible の数 | verify |
| P6 | 中継 research レーンの容量切れ | 単位の増えすぎ | P2 の枠 | relay の denied（research 2044）、no capacity の回数 | verify |
| P7 | 清算市場が 46 のまま | メモリ不足で改善ループが追加を見送り | — | 清算市場の数、空きメモリ | open |
| P8 | 反応が遅い（見回りは 60〜300 秒）→ 残りものしか見えない | 見回り型・中継の 2 秒キャッシュ・公開 RPC | fast_morpho_base（Morpho Base、12-14 13:05）と fast_aave_small（Aave v3 小口・4チェーン、13:40。記事どおり大手が取らない小口を狙う）。中継に X-QD-Fresh（キャッシュなし）。見回り型の liq_paper_aave・liq_paper_morpho は比較のため当面残す（fast が上回ったら止める） | since_block_ms_p50（→500 以下）、within_500ms_share（→0.9 以上）、won/tie/lost | verify |
| P9 | 狙いが記事と逆（清算・裁定に集中、一時的なエッジを拾えない） | 探し方がイベント別・本番の条件が「別々の日に5回」 | u_scout_tx_earners（全取引の流し見）、live-release の条件 1A（12-14 13:10） | earners の plausible 数（0→1以上）、1A を満たす候補（0→1） | verify |
| P10 | 本番の bot が 0 体 | 候補がまだ無い | 1A の候補が出たらその回に live/ を作りオーナーに上げる | 本番申請の数（0→1） | open |
