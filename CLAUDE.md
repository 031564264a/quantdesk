# quantdesk のルール（AI エージェントは必ず従う）

このリポジトリで作業する AI（Claude・DeepSeek・その他）向けの決まり。`.claude/hooks/guard.py` がこの一部を機械的に強制する。

## 1. お金と鍵（絶対）
- AI は実資金の取引を実行しない。署名・送金・入金・出金・本番 bot の起動をしない。これらはオーナー（人間）だけが行う。
- AI は秘密鍵・シードフレーズ・API キーの値を読まない、書かない、表示しない、コミットしない。鍵は AWS KMS（署名鍵）と Secrets Manager（API キー）にだけ置き、プログラムが起動時に読む（例：`bots/liq_paper_aave/run.sh`）。
- `aws secretsmanager get-secret-value`、`aws kms sign` を AI が直接実行しない。
- 本番の承認ファイル（サーバーの `/etc/quantdesk/live-approved/`）と停止スイッチ（`/etc/quantdesk/KILL`）は、オーナーだけが作る・消す。AI は触らない。
- `live/limits.yaml`（本番の損失上限）は、オーナーだけが変える。AI は上げる提案はできるが、書き換えない。

## 2. 本番化の手順
- paper → 本番は `.claude/skills/live-release/SKILL.md` の手順だけで行う。AI ができるのは「本番用コードとテストの用意」「判定の記録」「オーナーへの提案」まで。
- 本番 bot は必ず次を満たす：1回の最大損失を保証する仕組み（リバートする取引、送る額の上限、ガス上限）を名指しできる／`live/gate.py` の関門を起動時に通る／停止スイッチで止まる。
- 作った本人に採点させない：作り手（Claude）と判定役（DeepSeek、`bots/u_deepseek_judge`）は別のモデル。promote の判定は本番の「検討」に進む条件にすぎない。

## 3. やらないこと（法律・倫理）
- 他人の取引への割り込み（サンドイッチ・フロントラン）、脆弱性やバグの悪用、オラクル操作、ミキサー・賭博・制裁対象への関与。
- 速さ勝負（専用ノードや sequencer の近さで勝つ）に頼る bot。

## 4. 作り方
- bot は自己完結（他の bot や quantdesk を import しない）。小さな bot は runner の単位（`bots/<name>/unit.py`、`runner/README.md`）で作る。
- RPC は中継経由（`http://127.0.0.1:8545/<live|paper|research>/<chain>`）だけ。live レーンは本番 bot だけが使う。
- 変更の前後を数字で比べる。知見は `notes/` に「仮説・測定・結論」で書く（サーバーが wiki に取り込む）。
- コミットの末尾に `Co-Authored-By` と `Claude-Session` の行。main への force push はしない。
