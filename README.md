# quantdesk — 一人運用の暗号資産 bot 基盤（AI が作り・判定し・直す）

> **📊 [本番ダッシュボード](https://031564264a.github.io/quantdesk/)**（1 分ごとに更新：損益・日ごとのグラフ・残高・動いている bot）・[今日だけの画面](https://031564264a.github.io/quantdesk/#today)

オンチェーンで**実際に稼いでいる相手を見つけ、その手口をまねた小さな bot を作り、お金を使わない試し（paper）で確かめてから本番に出す**仕組みです。
AI は bot を作る・判定する・直す側にいます。取引そのものは、LLM を含まない自己完結したプログラムが行います。

## いまの成績（2026-12-31 時点）

| | 金額 | 中身 |
|---|---|---|
| 利益 | +0.17 ドル | 成功した取引 15 件の手取り（ガス代を引いた後） |
| 損失 | −3.10 ドル | 失敗した取引 22 件のガス代 |
| **差し引き** | **−2.92 ドル** | **まだ赤字です** |
| デプロイ代（別） | 6.45 ドル | bot の契約をチェーンに置いた費用。106 本（チェーンの受領書で数えた、実際に払った額） |

ダッシュボードと同じ数え方です（12-22 に止めた、自己資金で担保を持つ bot は入れていません）。最新の数字はダッシュボードを見てください。
paper の「試算の利益」は取れた額ではありません。読み方は [agents/process.md](agents/process.md) の 8。

## はじめに読むもの

| 知りたいこと | 文書 |
|---|---|
| 決まり（AI も人も必ず従う） | [CLAUDE.md](CLAUDE.md) |
| 進め方（何を測って、何を作るか） | [agents/process.md](agents/process.md) |
| 本番に出す手順 | [.claude/skills/live-release/SKILL.md](.claude/skills/live-release/SKILL.md) |
| 本番のプログラムの中身 | [live/README.md](live/README.md)・[live/shared/README.md](live/shared/README.md) |
| いま動かしている bot の一覧と理由 | [live/only_units.txt](live/only_units.txt) |
| オーナーの決定の記録 | [decisions/owner_log.md](decisions/owner_log.md) |

## 1. 全体の流れ

**測る → 決める → 作る → 審査 → 本番 → 比べる**（→ 次の「測る」へ）

1. **測る**：相手の過去 30 日以上の取引から、件数・手取り・「取れる状態が続いた秒」を数え、自分の遅れ・上限・残高で取れる額を出す。
2. **決める**：見込みの票 `bots/<単位>/prospect.json` が `tools/prospect.py` を通ったものだけ作る。
3. **作る**：まねた相手（ノート・アドレス・関数）を必ず書く。**自分で手法を発明しない。bot は自己完結（共通ライブラリを持たない）。** `runner/` が単位をまとめて動かし、成績表を作る。
4. **審査**：作った役とは別の役が契約の中身を確かめ、`live/ai_reviewed.json` に確かめた内容を書く。
5. **本番**：送る係（`live/ai_live.py`）が契約を置き、送る直前に毎回同じ取引を試してから、KMS の鍵で署名して送る。
6. **比べる**：見込みと実績の差を `notes/` に書く。外れが続いた型は、作るのをやめる。

## 2. 本番（`live/`）

| 動かすもの | すること | いまの状態（2026-12-31） |
|---|---|---|
| 送る係 `live/ai_live.py` ＋ `bots/<単位>/` | 清算・競売・割引買い。単位が見つけた取引を、送る係が確かめて送る | 動いている。動かす単位は [live/only_units.txt](live/only_units.txt) にあるものだけ（33 本。うち 2 本は試算だけ） |
| `live/bots/liq_flash_l2` | Aave v3 の清算（フラッシュローン。元手は要らない） | Polygon だけ動いている。ほかの市場は休み（理由は同じ場所の `rest_chains.json`） |
| `live/bots/liq_morpho_base`・`live/bots/morpho_hold_base` | Morpho の清算 | 停止中（`deploy/stopped.txt`） |

単位は、自分の契約を持つ形と、チェーンごとに 1 つの共有の実行契約（`live/shared/Executor.sol`）に手順だけを渡す形があります。

**本番の守り（どの bot も）**
- **1 回の損**：利益が出なければ取引ごと取り消され、失うのはガス代だけ。
- **損の上限**（[live/limits.yaml](live/limits.yaml)）：1 回 5 ドル・1 日 20 ドル（日本時間の朝 9 時に切り替わり）・全体 150 ドル。1 日と全体の上限を上げるのは、先にオーナーの確認が要る。
- **閉じ込めの守り**：手元に残るのが換金できるお金（ラップした native・WETH・USDC・USDT・DAI）だけで、その価値がガス代を超えるときだけ送る。確かめられないときは送らない。
- **お金と鍵**：署名鍵は AWS KMS、API キーは Secrets Manager。AI は鍵を読まない・自分で送金や署名をしない。入金はオーナーだけが行う。
- **スイッチ**：停止 `/etc/quantdesk/KILL`、自動リリース `/etc/quantdesk/AUTO_RELEASE`、承認ファイル `/etc/quantdesk/live-approved/`。オーナーだけが作る・消す。

## 3. サーバー（AWS）で動くもの

| もの | ファイル | 内容 |
|---|---|---|
| RPC の中継 | `quantdesk/agentdesk/rpc_relay.py`・`config/agentdesk.yaml` | `http://127.0.0.1:8545/<live\|paper\|research>/<chain>`。公開ノードと無料枠を束ねる。優先は live > paper > research |
| すぐ取り込む係 `qd-pull` | `deploy/qd-pull.sh`（15 秒ごと） | main に push があれば、その場で取り込み、コードが変わったプログラムだけを再起動する。push した側は `python tools/after_push.py` で、入ったか・落ちていないかを確かめる |
| 同期 `qd-sync` | `deploy/qd-sync.sh`（取り込みの直後と 15 分ごと） | main を取り込み、状態を wiki ブランチへ書く。コードが新しくなったプログラムを再起動する |
| runner | `runner/runner.py`・`runner/fast2.py` | 単位を動かす。2 つのプロセスに分けている（分担は `runner/fast_split.json`）。鍵に届かない利用者で動く |
| 送る係・通知 | `live/qd-ai-exec.service`・`live/qd-notify.service` | 依頼を確かめて送る／利益や損が出たら知らせる |
| 損益の記録 | `tools/pnl_watch.py`（15 分ごと） | 帳簿から、日ごとの利益・損失・デプロイ代を作る |
| ダッシュボードのデータ | `tools/live_now.py`（1 分ごと） | 損益・取引・残高・bot の状態・健康診断。画面は [index.html](index.html) |

止めているものと理由は `deploy/stopped.txt`。

## 4. 役割（だれが何をするか）

役割の指示は `.claude/agents/*.md`。2026-12-26 から、時間で動く回はオーナーの指示で止めていて、必要なときに呼び出して使います。

| 役割 | すること |
|---|---|
| 稼ぎ手 `earner` | 稼いでいる相手を調べ、まねた単位を作る（12-22 に偵察役 `scout` と作り手 `builder` を 1 つにした） |
| 判定役 `paper-judge` | 契約と単位を審査する。作った本人には採点させない |
| 本番運用役 `live-ops` | 本番の健康・損益・送信の記録を見て、異常のときだけ直す |
| メタ役 `meta`・研究役 `researcher`・整理役 `wiki-organizer` | 仕組みの偏りを直す／道具を足した効果を測る／ノートを畳む |
| オーナー（人） | 入金・承認ファイル・スイッチ・1 日と全体の損の上限・方針の決定 |

## 5. 記録

| 場所 | 中身 |
|---|---|
| `main` の `notes/` | 仮説・測定・結論。問題の台帳は `notes/problems.md`、提案と承認申請書は `notes/proposals/` |
| `wiki` ブランチ | サーバーが、取り込みの直後と 15 分ごとに書く状態（`status/pnl.json`・`status/ai_live*.json`・`status/live_*.json`・`status/runner*.json` など） |
| `livestatus` ブランチ | 1 分ごとの本番の状態（`live_now.json`）。ダッシュボードはこれを読む |

## 6. 手元での開発

```bash
pip install pandas numpy scipy pyyaml pytest requests eth-abi pycryptodome
python -m pytest -q tests
```
Windows では `PYTHONUTF8=1` を付け、`fcntl` を使う 3 つのテスト（`tests/test_agentdesk.py`・`tests/test_core.py`・`tests/test_redesign_2026_12_16.py`）を外す。
契約の sha 照合は、改行コードを CRLF にした clone では落ちる（`core.autocrlf=false` で clone すれば通る）。

- 良くなったかは数字で決める。変更の前後の値を `notes/` に残す。
- RPC は中継経由だけ。サンドイッチ・フロントラン・脆弱性の悪用・オラクル操作・ミキサー・賭博・予測市場・制裁対象には関わらない。
- コミットの末尾に `Co-Authored-By` と `Claude-Session` の行。main への force push はしない。

## 7. 以前の版（参考）

最初の版（v0.1〜v0.3）は、`PROMPT.md` の「One-Person AI Hedge Fund」を実装した CEX 向けのバックテスト・研究ゲート（`quantdesk/` の `cli.py`・`strategies/`・`research.py`・`ladder.py`）と、
合成ブロックでのオンチェーン見積もり（`quantdesk/onchain/`）、エージェント運用デスク（`quantdesk/agentdesk/`）でした。
今も `quantdesk/agentdesk/` の RPC 中継・wiki・関門は使っています。CEX 向けの部分（`python -m quantdesk.cli ...`）は動きますが、今の運用では使っていません。
