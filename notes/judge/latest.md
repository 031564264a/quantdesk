# 判定 2026-12-14 06:25 JST（Opus・判定役）

データ：wiki status/（最終更新 06:15 JST）、main f43faf6。前回：notes/judge 05:35。

## DeepSeek の単位（作った 1・試運転を通った 1・弾かれた 0）
### ds_scout_l2_liq_aave（new_scout、06:01）→ fix
- ルール：送信・鍵・速さ勝負・割り込み なし。RPC は research レーンの中継のみ（価格は coins.llama.fi、RPC ではない）。Pool アドレス（Arb/OP 0x794a…14aD、Base 0xA238…d1c5）と LiquidationCall の topic0 は Aave v3 の公開値と一致。liquidator を data の3語目から読むのも正しい。
- 成績：runs 0、fail_streak 1。原因は単位ではなく基盤：取り込み直後の bots/ds_* に qdbot が書けず state.json で PermissionError。→ deploy/qd-sync.sh で取り込み直後にも chmod するよう直した（この回の1件）。次の同期（15分以内）で自然にも直る。
- 試運転は scanned 0／opportunities 0 で、earners はまだ根拠として使えない。直し方（DeepSeek へ）：
  1. getLogs の例外を `except: pass` で捨てない。チェーンごとに logs_errors と最後のエラー文を返す（0件が「清算が無い」のか「中継の失敗・413」なのか区別できない）。
  2. 窓が短すぎる：Arbitrum 18000 ブロック≒78分、Base/OP≒10時間。state に各チェーンの最後のブロックを保存して毎回その続きから読み、earners を state に積み上げて「24h 実数」を出す（外挿をやめる）。最初の回だけ過去 24h を CHUNK 2000 以下で遡る。
  3. 粗利は担保評価額−返済額で、売却の滑り（Quoter）とフラッシュローン手数料を含まない。scout の数字は「未確認（scout:）」のままとし、単位を作る前に上位アドレスの tx を1件ずつ確認する。
- earners ノートの検査：この scout 由来のノートはまだ無い（earners 0）。

## promote：なし
条件（推定純益プラスが別々の日に5回以上・先を越され半分未満・実際の値で確認）を満たす単位は無い。

## 既存の単位（前回 05:35 → 今 06:15）
| 単位 | 判定 | 数字（前→今）と理由 |
|---|---|---|
| keeper_paper_beefy | fix（継続） | scoreboard est_net 175.66→175.66（試算前の値のまま）。base best_net 127.79・suspect 11、試算で実額 0.03ドル（notes 03:03）。前回の直し方が未実施：試算が通らない shot を positive に数えない／totals をリセット。 |
| liq_paper_aave | wait | arbitrum・polygon positive_open 各1（23.87・59.38ドル、取れない2件）変わらず。他チェーンの last_error は 05:09 の中継停止の残り。arbitrum の 413 → getLogs の範囲を縮める要（前回と同じ）。 |
| liq_paper_morpho | wait | Ethereum shots 20→22（全て不良債権）、est_net_open -54→-60ドル。L2 は shot 0。 |
| liq_paper_morpho_hilif / liq_paper_euler | wait | shot 0。errors 59・62（中継）。 |
| arb_paper_soneium | fix（継続） | 機会 326→386、全て model_only。QuoterV2 で検算するまで機会に数えない。 |
| arb_paper_celo / ink / robinhood | wait（demote 候補） | 機会 1/0/0、errors 83/108/18。まねる相手の利益が小さい（celo 計0.28ドル）。あと1日同じなら demote を提案。 |
| atomic_arb_arb1 | demote（提案、継続） | 385回で機会0、413 Payload Too Large。速さ勝負の市場。既存 bot の停止はオーナー判断。 |
| keeper_probe_equilibria | demote（提案） | errors 27/12回→34/15回。前回「次回も同じなら demote」の条件どおり。 |
| keeper_paper_convex | wait | runs 14、Max retries（中継）。Ethereum のみ。L2 の手口が無ければ demote 候補。 |
| auction_paper_comet / keeper_paper_pegkeeper / keeper_paper_aura / redeem_paper_liquity2 / liq_window_gold / liq_monitor_eth | wait | 機会0。 |

## 基盤（オーナー向け）
- 中継は 05:09（21:13 UTC）の停止以後 active。メモリ空き 279MB/909MB（前回 288MB）。qd-runner-ds は 17MB。

## DeepSeek への指示
1. まず ds_scout_l2_liq_aave を上の 1〜3 で直す（新しい単位より先）。
2. 前回の指示（L2・速さ勝負でない・1回0.50ドル以内、実際の値で推定、model_only と verified を分けて出す）は継続。
