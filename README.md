# quantdesk — 一人運用の暗号資産 bot 基盤（AI が作り・判定し・直す）

> **本番ダッシュボード（1 分ごとに更新）：https://031564264a.github.io/quantdesk/**
> 決まり（AI も人も必ず従う）：[CLAUDE.md](CLAUDE.md)。本番化の手順：[.claude/skills/live-release/SKILL.md](.claude/skills/live-release/SKILL.md)。

オンチェーン（Base・Arbitrum・Polygon ほか）で **実際に稼いでいる相手を見つけ、その手口をまねた小さな bot を大量に paper で動かし、
数字で勝ったものだけを本番に出す** 仕組みです。AI は bot を作る・判定する・直す側にいます。取引そのものは、LLM を含まない自己完結したプログラムが行います。

> ⚠️ 2026-12-18 時点で、本番の確定利益はまだ 0 です。paper の大きな推定純益の多くは見積もりだけで、受領書や同じ取引の試算では確かめられていません。

## 1. 全体の流れ

```
偵察（稼ぎ手を探す） → 作り手（まねた paper の単位を作る） → paper（runner で動かす）
      → 判定役（promote / fix / wait / demote） → 本番（live/、機械の関門を通ったものだけ）
      ↑                                                                    │
      └──── 利益ゼロの原因分析・メタ役・研究役・整理役（数字を見て仕組みを直す） ←┘
```

1. **偵察**：サーバーが全取引を流し見し（`bots/u_scout_tx_earners`、`tools/tx_skim.py`）、清算などのイベント台帳（`bots/u_event_ledger`・`bots/u_liq_missed`）と DefiLlama のプロトコル調査（`tools/llama_survey.py`）を作る。偵察役（AI）がそこから稼ぎ手を数千件まとめて仕分け、`notes/ledger/`・`notes/earners/` に書く。
2. **確かめ**：`bots/u_earner_verify` が稼ぎ手ノートの証拠の取引を受領書と値段で確かめる（片側だけの受け取り＝入金・借入は外す）。`bots/u_earner_follow` がまねるデータを集める。
3. **作り手**：まねた相手（ノート・アドレス・関数）を必ず書いて、1 市場 1 単位の paper の `bots/<name>/unit.py` を作る。**自分で手法を発明しない。bot は自己完結（共通ライブラリを持たない）。**
4. **paper**：`runner/` が単位をまとめて動かし、成績表（`runner/scoreboard*.json`）を作る。本番と同じ取引の eth_call でプラスだった回数が `positive_verified`。
5. **判定**：作り手と別のモデルの判定役が判定する。本番に進むのは `live-release` の 1A（失敗しても損はガス代だけで、dry run でガス代を引いてプラス）か 1B（5 回以上・別の日）を満たすものだけ。
6. **本番**：`live/` のプログラムが KMS の鍵で署名して送る。1 回・1 日・合計の損失上限、停止スイッチ、閉じ込めの守りを毎回通る。

## 2. 役割（だれが何をするか）

| 役割 | どこで動くか | すること |
|---|---|---|
| 偵察役 `scout` | この PC の Claude Code（10 分ごと） | 流し見の当たり・台帳から稼ぎ手を数千件まとめて仕分け、RPC の依頼を出す |
| 作り手 `builder` | この PC（10 分ごと）＋サーバーの Fable 5.2（`agents_fable/`） | まねた paper の単位（`bots/fb_*`）を作る |
| 作り手（ほか） | サーバー（`agents_ds/`・`agents_cx/`・`agents_free/`） | DeepSeek（`ds_*`）・Codex（`cx_*`）の単位。権限の無い利用者 qdbot で動く |
| 判定役 `paper-judge` | この PC（毎時）＋サーバーの ChatGPT（`agents_gpt/`） | promote / fix / wait / demote。作った本人には採点させない |
| 利益ゼロの原因分析 | この PC（20 分ごと） | 機会 → 試算成功 → プラス → 送信 → 着地 → 利益のどこで減るかを数字で決め、1 つずつ直す |
| 本番運用役 `live-ops` | この PC（毎時） | 本番 bot の健康・損益・送信の記録を見て、異常のときだけ直す |
| メタ役・研究役・整理役 | この PC（毎時） | 仕組みの偏りを直す／道具を足した効果を測って提案／wiki を畳む |
| オーナー（人） | — | 入金・承認ファイル・停止スイッチ・損失上限の変更・本番の最終判断 |

役割の指示は `.claude/agents/*.md`、目的と制約は `agents/objective.md`・`agents/roles.md`、作り手が読む文脈は `agents/context.md`。
AI の役割は RPC を自分で呼ばず、`requests/rpc/<id>.json` に依頼を書く（サーバーが答え、wiki の `status/rpc_answers/` に出す。1 依頼 3,000 件まで）。

## 3. サーバー（AWS）で常に動くもの

| もの | ファイル | 内容 |
|---|---|---|
| RPC の中継 | `quantdesk/agentdesk/rpc_relay.py`・`start_relay.sh`・`config/agentdesk.yaml` | `http://127.0.0.1:8545/<live\|paper\|research>/<chain>`。約 150 チェーン。公開ノード＋鍵付きの無料枠（Alchemy・Infura・Ankr・dRPC・Chainstack。起動時に chainId を確かめて使う）。レーンの優先は live > paper > research |
| 同期 `qd-sync` | `deploy/qd-sync.sh`（15 分ごと、root） | main を取り込み、状態を wiki ブランチへ。RPC の依頼に答える（`tools/rpc_requests.py`）。コードが新しくなった bot・runner・中継を再起動 |
| runner | `runner/runner.py`・`deploy/qd-runner*.service` | paper の単位をまとめて動かす。AI が作った単位は qdbot（AWS の認証情報に届かない）で別に動く |
| 全取引の流し見 | `tools/tx_skim.py`・`bots/u_scout_tx_earners` | 新しいブロックと過去分（さかのぼり）を読み、当たりを全部 `status/scout_tx_hits/` に残す |
| 本番の状態 | `tools/live_now.py`（1 分ごと → livestatus ブランチ・ダッシュボード） | 残高・損益・健康・送信 |

## 4. 本番（`live/`）

| bot | 手口 | 1 回の最大損失の保証 |
|---|---|---|
| `live/bots/liq_flash_l2` | Aave 系のフラッシュローン清算（Arbitrum・Polygon・Base ほか） | 利益が出なければ取引ごと取り消し（flashloan_revert） |
| `live/bots/liq_morpho_base` | Morpho Blue（Base）の清算。担保を同じ取引で全部売る | 届かなければ取り消し（atomic_revert） |
| `live/bots/morpho_hold_base` | 自己資金で清算して担保を持つ型 | 12-18 から新しい清算は送らない（閉じ込めを 0 にできないため。止める提案あり） |
| `live/ai_live.py` | 作り手の `bots/<単位>/live/`（Contract.sol・live.yaml）を機械の関門で調べてデプロイし、単位の依頼を送る | 関門：静的検査・サーバーでのコンパイル・paper の試算のプラス・guarantor |

本番の守り（どの bot も）：
- **お金と鍵**：署名は AWS KMS、API キーは Secrets Manager。AI は鍵を読まない・送金しない・本番 bot を手で起動しない。
- **上限**：`live/limits.yaml`（1 回 `x_per_tx_usd`・1 日 `n_daily_loss_usd`・チェーンごとのガス価格）。オーナーだけが変える。
- **停止スイッチ** `/etc/quantdesk/KILL`、承認ファイル `/etc/quantdesk/live-approved/`、自動リリースのスイッチ `/etc/quantdesk/AUTO_RELEASE`（オーナーだけが作る・消す）。
- **起動時の関門** `live/gate.py`。
- **閉じ込めの守り**（2026-12-18 オーナー指示）：送る直前に同じ取引を試しに動かし、手元に残るのが換金できるお金（ラップした native・WETH・USDC・USDT・DAI）だけで、その価値がガス代を超えるときだけ送る。確かめられないときは送らない。

## 5. 記録（wiki）

- `main` ブランチ：コード・役割の指示・`notes/`（仮説・測定・結論）。問題の台帳は `notes/problems.md`、提案は `notes/proposals/`。
- `wiki` ブランチ：サーバーが書く状態（`status/runner.scoreboard.json`・`status/live_*.stats_*.json`・`status/relay_stats.json`・`status/rpc_answers/`・`status/scout_tx_hits/` など）。
- `livestatus` ブランチ：本番の 1 分ごとの状態（`live_now.json`）。ダッシュボードはこれを読む。

## 6. 手元での開発

```bash
pip install pandas numpy scipy pyyaml pytest requests eth-abi pycryptodome
python -m pytest -q tests
```
Windows では `PYTHONUTF8=1` を付け、`fcntl` を使う 3 つのテスト（`tests/test_agentdesk.py`・`tests/test_core.py`・`tests/test_redesign_2026_12_16.py`）を外す。
契約の sha 照合 3 件は、改行コードを CRLF にした clone では落ちる（`core.autocrlf=false` で clone すれば通る）。

決まり（抜粋、全文は [CLAUDE.md](CLAUDE.md)）：
- 0→1 をしない。新しい単位には、まねた相手（`notes/earners/` のノート・アドレス・関数）を必ず書く。
- bot は自己完結（他の bot や quantdesk を import しない）。RPC は中継経由だけ。
- 良くなったかは数字で決める。変更の前後の値を `notes/` に残す。
- サンドイッチ・フロントラン・脆弱性の悪用・オラクル操作・ミキサー・賭博・予測市場・制裁対象には関わらない。
- コミットの末尾に `Co-Authored-By` と `Claude-Session` の行。main への force push はしない。

## 7. 以前の版（参考）

最初の版（v0.1〜v0.3）は、`PROMPT.md` の「One-Person AI Hedge Fund」を実装した CEX 向けのバックテスト・研究ゲート（`quantdesk/` の `cli.py`・`strategies/`・`research.py`・`ladder.py`）と、
合成ブロックでのオンチェーン見積もり（`quantdesk/onchain/`）、エージェント運用デスク（`quantdesk/agentdesk/`）でした。
今も `quantdesk/agentdesk/` の RPC 中継・wiki・関門は使っています。CEX 向けの部分（`python -m quantdesk.cli ...`）は動きますが、今の運用では使っていません。
