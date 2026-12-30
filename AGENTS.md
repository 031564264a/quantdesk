# quantdesk — Codex など Claude 以外の AI への指示

オーナー（人間）が Codex に直接指示して、このリポジトリで作業させるときの決まり。
（サーバーで自動で動く Codex ＝ `agents_cx/builder.py`・`agents_gpt/judge.py` は空のフォルダで動くので、このファイルは読まない）

## 0. 最初に読む
- **`CLAUDE.md` が決まりの正本。** 作業の前に必ず全部読み、そのとおりに従う。このファイルと食い違ったら CLAUDE.md が優先。
- 役を指示されたら（例：「scout として」「paper-judge をやって」）、`.claude/agents/<役>.md` を読んでその役として動く（ファイル先頭の `model:` の行は無視してよい）。役の表は `agents/roles.md`。
- 手順の決まった作業は `.claude/skills/<名前>/SKILL.md`（live-release・paper-loop・add-market）を読んで従う。
- 文脈：`agents/context.md`、失敗の理由コード：`agents/failure_codes.md`、手本：`notes/sources/aikawa-hibiki.md`。

## 1. 絶対にしないこと（CLAUDE.md の 1・3 の要点）
Claude には `.claude/hooks/guard.py` が機械で止めるが、**Codex には止める仕組みが無い。自分で守る。**
- 実資金の取引をしない：署名・送金・入金・出金・本番 bot（`qd-live-*`）の起動・有効化・再起動をしない。
- 秘密鍵・シードフレーズ・API キーの値を読まない・書かない・表示しない・コミットしない。`aws secretsmanager get-secret-value`・`aws kms sign`・`cast wallet` を実行しない。
- `/etc/quantdesk/live-approved/`（承認ファイル）と `/etc/quantdesk/KILL`（停止スイッチ）に触らない。
- `live/limits.yaml`（損失上限）を書き換えない（上げる提案は書いてよい）。
- このリポジトリは公開。Slack の Webhook URL・トークン・個人情報をコミットしない。
- サンドイッチ・フロントラン・脆弱性の悪用・オラクル操作・ミキサー・賭博・予測市場・制裁対象に関わるものを作らない。
- main への force push をしない。

## 2. 作り方（CLAUDE.md の 4・5 の要点）
- 自分で手法を発明しない。新しい bot には、まねた相手（notes/earners のノート・アドレス・関数）を必ず書く。作るのも審査するのも、見込みの票（`bots/<単位>/prospect.json`）が `python tools/prospect.py bots/<単位>` を通り、decision が build の単位だけ（試算でプラスが出た単位の審査は今までどおり。CLAUDE.md 6）。
- bot は自己完結（他の bot や quantdesk を import しない）。小さな bot は `bots/<name>/unit.py`（`runner/README.md`）。Codex が作る単位は `bots/cx_*`。
- RPC は中継 `http://127.0.0.1:8545/<paper|research>/<chain>` だけ。`live` レーンは使わない。
- 本番用（`live/`）に出すのは `.claude/skills/live-release/SKILL.md` の手順だけ。AI ができるのは本番用コード・テスト・申請書の用意まで。
- 良くなったかは数字で決める。変更の前後の値と比べた指標を `notes/` に「仮説・測定・結論」で書く。
- 受け取るもの（担保・報酬）が DEX で実際に売れるか・償還できるかを必ず確かめる（sUSDX で換金できず損した。notes/2026-12-17-0230-live-incidents.md）。

## 3. 手順
1. `git pull` してから始める。
2. 変更したら `python -m pytest -q tests` を通す。落ちたらコミットしない。
3. コミットは日本語で何をなぜ変えたかを書き、末尾に次の行を付ける：
   ```
   Co-Authored-By: Codex <noreply@openai.com>
   ```
4. main に push してよい（force push は不可）。サーバーの qd-sync が 15 分ごとに取り込む。サーバーに入って直接変えない。
5. 終わったら、オーナーに日本語で短く報告する（変えたファイル・テストの結果・オーナーがやること）。

## 4. 判定役との関係
作った本人に採点させない。Codex が作った `bots/cx_*` は Codex（ChatGPT の判定役）ではなく Opus が判定する。Codex に判定を頼まれたときは、自分が作った単位を判定しない。
