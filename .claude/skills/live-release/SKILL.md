---
name: live-release
description: paper で見込みのある bot を本番（実資金）に出す準備をするときに使う。AI は本番用コード・テスト・申請書の用意までで、鍵・入金・承認・起動はオーナーが行う。
---

# paper → 本番の手順

AI（Claude・DeepSeek）が行うのは 1〜5 まで。6 以降はオーナーだけが行う。CLAUDE.md の「お金と鍵」が最優先。

## 1. 候補の条件（2026-12-14 12:44 オーナー指示で改定：一時的なエッジも本番に出せるように）
どちらか一方を満たすこと。

### 1A. 失敗しても損がガス代だけの手口（guarantor が atomic_revert / flashloan_revert）
- 本番 bot が送るのと同じ取引（同じ calldata）を、実際のブロックの状態で eth_call（または eth_simulateV1）して、
  ガス代を引いてプラスになったことが **1回でも**あれば採用（2026-12-14 12:47 オーナー指示：一過性のものは回数にこだわらない）。
  失敗しても損はガス代だけ（リバート）なので、回数を待つより早く出して本番の結果で判断する。
- まねる相手が実在する：notes/earners のノートがあり、u_earner_verify の判定が plausible（借りた額を利益に数えていない）。
- 速さ勝負の手口なら、paper の won/tie/lost で won か tie が lost より多い（fast_* の bot の stats）。
- 1回の最大損失（ガス上限 × 最大ガス価格）が live/limits.yaml の x_per_tx_usd 以下。
- 判定役（ChatGPT の Codex か Opus。作り手の DeepSeek とは別のモデル）が promote。

### 1B. それ以外の手口（リバートで守れないもの）
- paper で「推定純益がプラスの機会」が **5回以上**、別々の日に出ている。
- そのうち他者に先を越されたもの（lost）が半分未満。先を越された場合も、何秒差かが分かっている。
- 推定の前提（ボーナス率、担保が使えるか、スワップの流動性、ガス代）を、オンチェーンで実際の値に置き換えて再計算してもプラス。
- 判定役（ChatGPT の Codex か Opus）が promote。作り手と判定役が別のモデルであること。

## 2. 本番用コードを書く（`live/bots/<name>/`）
- paper の bot をコピーせずに書き直す。送信部分は「1つのトランザクションで完結し、利益が出なければリバートする」形にする（フラッシュローン＋清算＋スワップ＋最低利益のチェック）。
- 1回の最大損失を保証する仕組みを `live/bots/<name>/manifest.yaml` の `guarantor` に名指しする：atomic_revert / flashloan_revert / fixed_size_cap / gas_only。ガス上限（maxFeePerGas と gasLimit）を必ず付ける。
- 署名は AWS KMS の鍵（`KMS_KEY_ID` 環境変数で受け取る）で行う。秘密鍵をファイルや環境変数に置かない。
- 起動時に `live/gate.py <name>` を通す（ExecStartPre）。関門を通らなければ起動しない。
- RPC は中継の live レーンだけ。Ethereum では公開メモリプールに流さない送信経路（Flashbots Protect など）を使う。

## 3. テスト
- フォーク環境（anvil など）で、実際に起きた清算・機会のブロックを再現し、利益が出る場合と出ない場合（リバート）の両方を確認する。
- 損失の上限を超える入力（巨大なガス代、価格の急変）でリバートすることを確認する。

## 4. 申請書を作る（`live/requests/<name>.md`）
期待値、1回の最大損失とその保証、1日の損失上限、必要な残高（チェーンごとのガス代の通貨と運用資金）、止める条件、paper とテストの証拠（notes と status へのリンク）を書く。

## 5. オーナーに提案する
申請書へのリンクと、オーナーがやること（下の 6〜9）を短く報告する。返事を待たずに他の作業を続ける。

## 6〜9（オーナーだけ）
6. `live/limits.yaml` の上限を確認・設定する。
7. KMS の署名鍵のアドレスに、必要な額だけ入金する（中間ウォレット方式。メインのウォレットは使わない）。
8. サーバーで承認ファイル `/etc/quantdesk/live-approved/<name>.json` を作る（中身は `live/requests/<name>.md` の上限と同じ値）。
9. `sudo systemctl enable --now qd-live-<name>` で起動する。止めるときは `sudo touch /etc/quantdesk/KILL`（全本番 bot が止まる）か `sudo systemctl stop qd-live-<name>`。
