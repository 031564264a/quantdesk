# quantdesk — 一人運用のクオンツ基盤 v0.1

> **本番ダッシュボード（1 分ごとに更新）：https://031564264a.github.io/quantdesk/**

元のプロンプト「One-Person AI Hedge Fund Vol.02」を `PROMPT.md` で最適化し、その仕様をPythonで実装したものです。
研究 → ゲート判定 → ペーパー → 段階的に本番、の順に進む **証拠ベースのデスク** です。

> ⚠️ 同梱の合成データでの損益は、配管（データ・執行・リスク）のテスト用です。エッジがある証拠ではありません。
> 合成データでは basis_clip と pair_spread が多くのゲートを通りますが、これは生成器が「収束する」ように作ってあるためです。
> 実データで検証してください。

## セットアップ
```bash
pip install pandas numpy scipy pyyaml pytest   # 実取引所につなぐ場合は ccxt も
python -m pytest -q tests
```

## 使い方
```bash
python -m quantdesk.cli gen-data --days 120          # 合成データ（実データがあれば不要）
python -m quantdesk.cli validate                      # 重複除去・異常値隔離・カバレッジ → data/clean/data_report.md
python -m quantdesk.cli backtest                      # 全戦略＋リスク上限込みのリプレイ → runs/<id>/
python -m quantdesk.cli research [--bot pair_spread]  # 8つの研究ゲート → research/gates.md（全戦略で約5分）
python -m quantdesk.cli report --run runs/<id>        # 朝ブリーフ・週次ボード・インシデントレビュー
python -m quantdesk.cli ladder status
python -m quantdesk.cli ladder promote --bot pair_spread --approved-by <あなたの名前>   # 昇格はオーナー承認が必須
python -m quantdesk.cli import-exness --ticks ticks.csv --symbol XAUUSD              # Exness のティックCSV → 1分足
```

実データを使うとき：1分足CSV（`ts, open, high, low, close, volume` ＋任意で `buy_vol, sell_vol, bid, ask, depth, liq_vol, funding_rate`）を
`quantdesk.data.io.load_ohlcv_csv` で読み、`save_dataset` で `data/raw/<name>/` に保存してから validate します。
必須データが足りない戦略は自動で無効になり、`incomplete_data` と記録されます。たとえば Exness の XAUUSD で使えるのは range_trap と pair_spread だけです。

## 構成（プロンプト第4節の5部品）
| 部品 | ファイル | 役割 |
|---|---|---|
| Recorder | `data/io.py`, `data/validate.py`, `live.py` | 追記専用の生データ、manifest のハッシュ、隔離、カバレッジ |
| Research | `strategies/*`, `research.py`, `ledger.py` | 5戦略（ベクトル化された純関数）、8ゲート、探索予算（1日40パターン） |
| Execution | `execution.py`, `engine.py`, `adapters/*` | 1分クロックのイベント駆動、ペーパー約定モデル、冪等送信 |
| Risk | `risk.py`, `engine.py` | 送信前のリスク予約、heat・銘柄上限、日次・スリーブ・デスクのストップ、レバレッジ、指標発表前後の凍結 |
| Owner | `ladder.py`, `decisions/owner_log.md` | 承認なしでは昇格できない。drift でロールバック |

## 設計のポイント
- **未来データの禁止**：戦略は確定足だけを使う純関数です。ゲート7で、シグナル20件をその時点までのデータで再計算し、一致することを確認します。
- **同じコードで動く**：リプレイとペーパー（`live.paper_loop`）は同じ `Engine` と同じ `compute` を通ります。ペーパーの状態は、追記専用の生データから毎回リプレイして再構築します（再起動に強い）。
- **コストを含めた予算**：1回のリスクには想定往復コストも含めます。往復コストがストップ幅の50%を超えるシグナルは見送ります（`stop_too_tight_vs_cost`）。
- **コスト×2のストレス**：判断は基準コストで行い、約定だけを悪化させます（同じトレードで悪い約定になった場合を測る）。
- **損失の分類**：A 想定内 / B 執行（ヘッジ失敗、窓開けで2倍超のスリッページ） / C 相場条件外 / D 1.5Rを超える損失。
- **ペアの片側失敗**：`leg_fail_prob` の確率で2本目を約定させず、次の足で1本目を手仕舞う経路を常にテストします。

## 未実装・今後の作業
- 本番の発注ループ（ccxt アダプタは骨組みだけで、testnet での検証が必要）。本番ガードは `live.assert_live_allowed` です（mode=live、`QD_LIVE_CONFIRM=yes`、ladder が pilot 以上）。
- 板のシーケンス番号の検証（L2の差分フィード）。今は1分足単位でのギャップ検出だけです。
- `ladder.min_episodes` の照合は、ペーパー台帳（`episodes_paper`）の件数で行います。

## オンチェーン：アトミック裁定・清算（研究用、v0.2）
```bash
python -m quantdesk.cli onchain     # 合成ブロックで「機会数 → 入札前利益 → 競争後の手取り」を見積もる → research/onchain_estimate.md
```
| ファイル | 内容 |
|---|---|
| `quantdesk/onchain/amm.py` | 定数積AMM（V2）と、V3の現在ティック内の近似 |
| `quantdesk/onchain/arb.py` | base→X(→Y)→base の2〜3ホップ循環探索、最適投入額（三分探索）、ガス控除 |
| `quantdesk/onchain/liquidation.py` | Aave v3型のヘルスファクター、クローズファクター（50%／HF<0.95なら100%）、ボーナス、フラッシュローン・スワップ・ガス控除 |
| `quantdesk/onchain/sim.py` | 合成ブロックの再生、勝率×入札割合の競争モデル、月次の感応度表 |
| `contracts/AtomicArb.sol` | 利益が出なければリバートする循環裁定コントラクト（**未コンパイル・未テスト**） |
| `contracts/FlashLiquidator.sol` | フラッシュローン→清算→スワップ→返済（**未コンパイル・未テスト**） |

- 損益を決めるのは `config/onchain.yaml` の `competition.win_prob`（勝率）と `bid_share`（入札で差し出す割合）です。L2ではリバートしてもガスを払うので、勝率が低いまま全部の機会に挑むと赤字になります。
- サンドイッチなど、他人の取引に割り込んで損をさせる手法は実装していません（対象外）。
- 実運用に進む前に必要なこと：アーカイブノードで過去ブロックを再生し、「自分のボットの遅延で取れたはずの件数」を数えること。コントラクトは foundry でフォークテストすること。

## エージェント運用デスク（v0.3、参考：note「一人AIで MEV bot を作らせる」系の設計）
LLMは bot を作る・判定する・直す側に置きます。取引そのものは、LLMを含まない自己完結したプログラムが行います。

| 部品 | ファイル | 参考記事の課題への対策 |
|---|---|---|
| 目的関数と制約 | `agents/objective.md` | J から **LLM・インフラ費を差し引く**（記事の J は差し引いていない） |
| 5つの役割 | `agents/roles.md` | 稼ぎ手／paper判定／本番運用／メタ役／研究役。トークンを大きく使うのは2つだけ |
| 道具の目録 | `agents/catalog.md` | 道具を足したら1行足す |
| wiki | `quantdesk/agentdesk/wiki.py` | 1書き込み＝1 git コミット。**類似ページの新規作成をコードで拒否**。検索は上位10件で打ち切り。閲覧ログと評価セット |
| RPC中継 | `quantdesk/agentdesk/rpc_relay.py` | レーン live > paper > research、枠の残量で振り分け、エラー種別ごとのクールダウン、キャッシュ |
| 機械関門 | `quantdesk/agentdesk/gates.py` | 最大損失と**その保証者の名指し**、X・n、禁止語、**bot の自己完結（共有 import 禁止）** |
| 判定の分離 | `gates.check_judge` | 作り手と判定役は、役割もモデルも別でなければ拒否 |
| 台帳・提案 | `quantdesk/agentdesk/store.py` | 人の操作は `answer <id> adopt|reject|hold` だけ。**探索の偏りと「調べただけ」の比率**を `status` に表示 |

```bash
python -m quantdesk.agentdesk.cli status
python -m quantdesk.agentdesk.cli rpc serve            # 別ターミナルで常駐
python -m quantdesk.agentdesk.cli bot new my_bot --author earner/deepseek
```
各役割は、使っているエージェント実行環境（Claude Code のヘッドレス実行など）から、`objective.md` ＋ `catalog.md` ＋ `roles.md` の該当する節をプロンプトにして定期起動します。
