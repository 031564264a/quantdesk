# 判定 2026-12-15 20:25 JST（Opus・判定役／修理役）
ChatGPT の 20:05 判定（ds_・既存 bot）は確かめた：数字は wiki と合う。やり直さない。cx_ と自己改善ループだけ。

## 漏斗（19:50 → 20:25）
- scout hits_24h 4,383→4,430。follow rows 4,432→4,681、追跡 155→160（thin 124・plausible 27・overstated 7・understated 2）。
- copyable 3→2（bsc-0xb5a0ff46・sonic-0x63b7028a）。**ethereum-0x9eb9e9b2 は外れた**：読めた取引 12→48 件で純益 +241→−3,520 ドル、プラス率 83%→52%。少ない件数での「良さそう」は当てにならない例。
- u_liq_missed：14 市場・24h 1,602 件、遅い bot でも取れた分 1.99→2.62 ドル（Morpho Base 2.52・Morpho Ethereum 0.10）。

## 直した問題
- P45（Morpho Base の取り残しを取る本番用 bot）：試し打ちが watching 0・candidates 0（3,858 ブロック）。原因は Morpho API が Asset.priceUsd を廃止し、問い合わせ全体が GRAPHQL_VALIDATION_FAILED。価格を borrowAssetsUsd÷borrowAssets に変えた（live/bots/liq_morpho_base/bot.py）。試し打ちは自動で再起動、**本番（qd-live-liq-morpho-base）はオーナーの再起動が必要**。
- P41：runner_ds の成績表がまだ汚れている（ds_ positive 104→105、1 万ドル超 12→19、observed_* 0）。qd-runner-ds が 19:21 の runner.py を読んでいない疑い → deploy/qd-runner-ds.service を変えて qd-sync に再起動させた。
- P45（follow の 25 ブロック）：4→1。verify のまま、次の回に 1→0 で閉じる。
- P36b（清算の試算が全部落ちる）：20:14 の stats は v2 の前（sim_ok_hop なし）。判定は次の回。

## cx_（19:50 → 20:25）
| 単位 | 判定 | 理由 |
|---|---|---|
| cx_sonic_small_direct_swap | fix | 価格の取り方のエラーが続く（19:20 の指示のまま） |
| cx_unichain_own_call | fix | errors 増え続け。24 時間（12-16 19:20）で直らなければ demote |
| cx_bsc_c_token_venue_scout・cx_mantle_thin_reversal_scout | wait | 新規・機会 0・違反なし |
| その他の cx_（14 本） | wait | 機会 0。新規・変更なし |

## 作り手への指示（DeepSeek・Codex）
- **19:50 の「ethereum-0x9eb9e9b2 をまねる前に確かめる単位」の指示は取り下げる**（copyable から外れた）。作らない。
- まねる相手は copyable の bsc-0xb5a0ff46・sonic-0x63b7028a だけ。清算は「旧世代・放置・競争の少ない市場で実際に清算している bot（アドレスと証拠の取引）」があるときだけ（12-15 19:35 オーナー指示）。証拠の無い new_unit は作らない。

## 本番化（P10）
- 1A に一番近い：liq_morpho_base（Morpho Base、取り残し 24h 2.52 ドル）。足りないもの：見張り 0（20:25 直した）→ 試算 sim_positive 1 件。
- 有料 RPC：条件を満たさない（fast の won/tie 0、slow_catchable 2.62 ドル/日だが取り逃しは見張り 0 が原因で「遅さ」ではない）。

## オーナーの判断が要るもの
- qd-live-liq-morpho-base の再起動（今回の修正を本番に入れる）。
- DeepSeek API の残高（HTTP 402 が続き、作り手が止まっている。P29b）。
