# 未解決の問題（改善ループが毎回読み、直し、数字で確かめる台帳）

書き方：1問題1行の表。状態は open → fixing → verify → closed。verify は「直した後の数字」が出るまで閉じない。
同じ問題が直らないまま 3 回続いたら、手を変える（別の原因を疑う）か、オーナーに上げる。

| ID | 問題 | 最も疑う原因 | 打った手（日時） | 確かめる数字（前→目標） | 状態 |
|---|---|---|---|---|---|
| P1 | 利益が 0 のまま（最重要） | 見回り型で遅く、取れる清算は他者が数秒以内に取り、残りもの（不良債権・凍結市場）しか見えない | u_liq_missed で取り逃しを計測（12-14 12:55） | same_block の割合、slow_catchable_net_usd（24h）。判断基準は notes/2026-12-14-1230-why-profit-zero.md | verify。15:20：24h で aave_arbitrum 1件（>300s、−0.02ドル、slow_catchable 0）→基準の「どちらも小さい」寄り。12-15 13:00 に最終判断 |
| P2 | DeepSeek が判定を無視して新規を量産 | プロンプトが「新規を優先」、1時間最大12個 | builder.py の機械的な枠（12-14 12:15、1時間3つ・動く30まで）。直したばかりの単位の再修正も禁止（12:40） | 新規 12→1/時、連続修正 3→0（3回とも rejected、13:20 確認） | closed |
| P3 | Arbitrum の Aave が 413 で見えない | multicall が大きすぎる／rate limit で縮みすぎ | 13:20 大きさのエラーだけで縮める | 14:30：errors 266→266（増えない）、updated 220分前→4分前 | closed（14:30 Opus） |
| P4 | Euler Base の借り手が 3 人 | Base の無料提供元はどこも直近1万ブロックより古いログを断る（中継は正しく回しているが受ける先が無い） | 中継の振り替え（12:55） | 14:30：n_accounts 3→4、9.4日分で backfill_stopped（keyless 10000 blocks）。狙いの変更（清算の拡大はしない）で保留。archive が要るので有料 RPC と一緒にオーナー判断 | 保留 |
| P5 | 稼ぎ手の数字が未検証（11.9万ドルの疑い） | scout が借りた額を利益に数える | u_earner_verify（12:55） | 13:15：checked 10、plausible 2、overstated 1、no_profit 6（11.9万ドルは no_profit で確定）。Optimism は無料提供元が archive を断り unverified | fixing（15:20 Opus：plausible 2→6 に急増。6件とも1取引数千〜数万ドル・ガス≒0で資金移動の疑い。原因＝tx.value を出金に数えず・片側だけの入金も利益扱い→ tx.value を出金に、出<入の半分は one_sided、m=2 で全件やり直し。目標：再判定の plausible は in/out が近いものだけ） |
| P6 | 中継の容量切れ | 単位の増えすぎ／fast_* の毎ブロック読み | P2 の枠 | 14:30：denied research 266→855、paper 2088→7106（fast_morpho_base 23416 件・arbitrum 19239 件が上位）。目標未達 | fixing |
| P7 | 清算市場が 46 のまま | メモリ不足で改善ループが追加を見送り | — | 清算市場の数、空きメモリ | open |
| P8 | 反応が遅い（見回りは 60〜300 秒）→ 残りものしか見えない | 見回り型・中継の 2 秒キャッシュ・公開 RPC | fast_morpho_base（Morpho Base、12-14 13:05）と fast_aave_small（Aave v3 小口・4チェーン、13:40。記事どおり大手が取らない小口を狙う）。中継に X-QD-Fresh（キャッシュなし）。見回り型の liq_paper_aave・liq_paper_morpho は比較のため当面残す（fast が上回ったら止める） | since_block_ms_p50（→500 以下）、within_500ms_share（→0.9 以上）、won/tie/lost | fixing（13:20：p50 514ms・500ms以内 48.5%・head_gaps 97%・won/tie/lost 0。無料 RPC では届かない見込み→有料 RPC をオーナー判断に。u_liq_missed 24h 後に決める） |
| P9 | 狙いが記事と逆 | u_earner_verify が 6 時間に 1 回、毎回同じ上位 10 件（推定額の大きい誤り）を確かめ直し、135 件中 10 件しか見ていない → 新しい候補（Polygon 0x80556d63 等）が確かめられず Codex も skip | 14:30 Opus：確かめ済みは飛ばして次の 10 件、1 時間に 1 回、累計を cumulative に | 累計 checked（10→40 以上／3 時間）、plausible（2→3 以上）、1A 候補（0→1） | verify |
| P10 | 本番の bot が 0 体 | 候補がまだ無い | 1A の候補が出たらその回に live/ を作りオーナーに上げる | 本番申請の数（0→1） | open |
| P11 | fast_aave_small の Optimism が借り手 0・errors 306/307 | 遡りの archive 拒否で毎回例外 | 13:20 遡りが断られたら諦める | 14:30：errors 625→625（blocks 1510→1960 で増えない）、borrowers 0→6 | closed（14:30 Opus） |
| P8a | fast_morpho_base が 0.5 秒にわずかに届かない | 処理は p50 96ms で十分。残り約 330ms は新ブロックに気づく遅れ（0.25 秒ごとの eth_blockNumber を中継経由で複数の公開提供元に回し、遅れた提供元に当たる）。head_gaps 5393/7920（68%）で 2 ブロック以上飛ぶ | 13:35 毎ブロックは oracle だけ | 14:30：since_block p50 514→407→424ms、500ms 以内 48.5→59.3→57.7%、won/tie/lost 0/0/0。目標未達2回。次の手：単一の速い提供元に固定（有料 RPC の WebSocket newHeads、または Base の Flashblocks）→ オーナー判断 | fixing（オーナー判断）。15:15：408ms・58.2%（目標未達3回目→オーナー判断） |
| P8b | fast_aave_small の見張りが 0 人、Optimism は 306 回連続エラー | Borrow ログ 1 日分では借り手が少ない | 遡り 30 日・10 分に 1 回（13:35） | 14:30：borrowers base 140・arb 560・polygon 138・op 6（遡り 70〜118 時間まで進行中）、watching 0→3（polygon）、op errors 増えない | verify（遡り 720 時間到達を待つ） |
| P12 | 稼ぎ手の数とまねるデータが圧倒的に足りない（ノート約100・plausible 2・証拠の取引は1人1〜5件） | 流し見が 6 チェーン・5分に2ブロックだけ。稼ぎ手を追いかけて取引を集める仕組みが無い | u_scout_tx_earners を 24 チェーン・2分ごとに、u_earner_follow（稼ぎ手ごとに取引を数十件集める）を追加、作り手の材料に dataset を入れた（15:25） | plausible（2→10）、rows_total（0→500）、dataset を根拠にした新しい単位（0→1） | verify |
| P13 | 作り手が空回り（DeepSeek：直したばかりの単位を選んで弾かれ 4 周中 3 周が空振り、新規 0。Codex：4 回続けて skip） | 指示に「今は直せない単位」が無い。本物の稼ぎ手のノートが材料に入っていない（新しい順 12〜15 件だけ） | 直せない単位を指示に明記、新規は本物の手口から、本物と確かめた全ノートの全文を両方に渡す（15:35） | 1 時間あたりの pushed（DeepSeek 新規 0→1 以上、Codex 0→1 以上）、rejected の「直したばかり」（3/回→0） | verify |
| P14 | 利益 0 の一番の要因（15:45 時点の判断）：まねる本物のエッジがまだ1つも無い | 流し見の候補の大半が偽物（片側だけの入金・薄いトークンの価格・借入の取り違え）、検証が 1 時間 10 件で詰まる。清算は 24 時間 1 件で速さは今は効かない | 流し見：片側だけの入金を除外、価格の信頼度 0.9 未満を使わない、1 取引 2,000 ドル超を除外。検証を 1 時間 30 件に（15:45） | plausible（2→10）、plausible のうち清算以外（0→1）、1A の本番候補（0→1） | verify |
| P15 | 見ている市場・チェーンが少ない（あいかわさん約90チェーンに対し、清算の計測 4 市場・速い bot 4 チェーン・流し見 24 チェーン） | 少数で始めていた | u_liq_missed 4→29 市場、fast_aave_small 4→14 チェーン、u_scout_tx_earners 24→53 チェーン（15:55） | 各 unit の errors が増えすぎない・空きメモリ 200MB 以上を保つ、清算の件数/日・候補の数が増える | verify |
