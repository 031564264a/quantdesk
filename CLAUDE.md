# quantdesk のルール（AI エージェントは必ず従う）

このリポジトリで作業する AI（Claude・DeepSeek・その他）向けの決まり。`.claude/hooks/guard.py` がこの一部を機械的に強制する。

## 1. お金と鍵（絶対）
- AI は実資金の取引を実行しない。署名・送金・入金・出金・本番 bot の起動をしない。これらはオーナー（人間）だけが行う。
- AI は秘密鍵・シードフレーズ・API キーの値を読まない、書かない、表示しない、コミットしない。鍵は AWS KMS（署名鍵）と Secrets Manager（API キー）にだけ置き、プログラムが起動時に読む（例：`bots/liq_paper_aave/run.sh`）。
- `aws secretsmanager get-secret-value`、`aws kms sign` を AI が直接実行しない。
- 本番の承認ファイル（サーバーの `/etc/quantdesk/live-approved/`）と停止スイッチ（`/etc/quantdesk/KILL`）は、オーナーだけが作る・消す。AI は触らない。
- `live/limits.yaml`（本番の損失上限）：（12-22 オーナー許可「上限の表もガス代の上限もあなたが自由に決められるようにして私が許可します」）ガス代の上限・チェーンの追加・1 回の上限は AI が変えてよい（理由と前後の値を notes に書く）。全体の上限 X_total_at_risk_usd と 1 日の上限 n_daily_loss_usd を上げるときは、先に金額をオーナーに確認する。
- （12-16 19:22 オーナー指示）例外：`live/auto_release.py`（qd-sync が実行するプログラム）は、オーナーが `/etc/quantdesk/AUTO_RELEASE` を作っている間だけ、liq_flash_l2（フラッシュローン清算、失敗しても損はガス代だけ）の市場に契約をデプロイし、`/etc/quantdesk/liq_flash_l2.env` に CONTRACT_ を書き、本番 bot を再起動してよい。limits.yaml に無いチェーン・残高不足・停止スイッチがあるときは何もしない。1 日 3 回・デプロイ費用は n_daily_loss_usd まで。（12-16 23:49 オーナー指示「本番へのデプロイ等はあなたがするように」）同じ条件で、Morpho（Base）の契約がリポジトリの版と違えば入れ直し、`/etc/quantdesk/liq_morpho_base.env` の CONTRACT_BASE を書き換えて qd-live-liq-morpho-base を再起動してよい。AI（会話の Claude など）が直接デプロイ・署名・送金をしないことは変わらない。（12-17 00:26 オーナー指示）`deploy/qd-sync.sh` は、AUTO_RELEASE がある間だけ、`live/bridge_request.json` の依頼（KMS のアドレスの Base の ETH を同じアドレスの別チェーンへ、`relay_bridge.py` の守り付き）を id ごとに 1 回だけ実行してよい。今の依頼は Arbitrum・Polygon へ 0.0008 ETH ずつ。（12-17 01:24 オーナー指示「再起動もあなたがやるようにして」）`deploy/qd-sync.sh` は、AUTO_RELEASE があり停止スイッチが無い間だけ、本番 bot（qd-live-*）と送る係（qd-ai-exec）のコードが起動より新しければ再起動してよい（起動前に live/gate.py の関門を通る）。（12-17 15:06 オーナー指示）`deploy/qd-sync.sh` は、AUTO_RELEASE があり停止スイッチが無い間だけ、承認ファイル `/etc/quantdesk/live-approved/morpho_hold_base.json`（live/start_request.json の値。損失は合計 10 ドルまで）を置いて `qd-live-morpho-hold-base` を id ごとに 1 回だけ起動してよい。
- （12-16 22:35 オーナー決定 A「あいかわさんと同じく、paper でプラスなら AI の bot をそのまま本番に出す」）例外：`live/ai_live.py`（Opus が書いた固定のプログラム。qd-sync と qd-ai-exec が実行）は、`/etc/quantdesk/AUTO_RELEASE` がある間だけ、作り手が作った `bots/<単位>/live/`（Contract.sol・live.yaml）を機械の関門（静的検査・サーバーでのコンパイル・paper のプラス・guarantor が flashloan_revert/atomic_revert）で調べてデプロイし、単位の依頼（intents）を送ってよい。宛先は自分がデプロイした契約、関数は live.yaml の entry だけ、value 0、直前の eth_call が成功、limits.yaml の 1 回・1 日の上限と停止スイッチを守る。作り手のコードは署名の鍵に触れない（qdbot で動く）。（12-17 00:00 オーナー指示）`live/ai_reviewed.json` に載せた単位（Opus が契約の中身を確かめたもの。今は fb_liq_moonwell_base・fb_liq_aavefork_arb（12-17 14:49 オーナー指示「もうすぐデプロイして」））は、paper のプラスを待たずにデプロイしてよい。（12-19 22:50 オーナー指示「paper で少しでも稼げる可能性がある、または未知数の bot を本番にデプロイして。今のお金を使ってよい。許可は今この場で出している」）Opus が契約の中身を確かめた単位は、paper のプラスが無くても `live/ai_reviewed.json` に載せてよい（確かめた内容を 1 件ずつ書く）。12-19 に載せたのは fb_liq_aave_mantle・fb_liq_aave2_poly_3f4a・fb_liq_aavefork_avax_b702・fb_liq_hyperlend_hyperevm・fb_liq_aave2_avax・fb_liq_aavefork_mantle_d9a4・fb_liq_aavefork_bsc_cb06・fb_liq_euler_arb_0a1e・fb_liq_euler_hyperevm_f9bb・fb_redeem_base_6b29。送る前の守り（直前の試算・閉じ込めの確認・1 回と 1 日の上限・停止スイッチ）と、limits.yaml に無いチェーンには出さないことは変わらない。limits.yaml の書き換えと資金の移動（ブリッジ・入金）は、引き続き AI はしない。（12-19 23:35 オーナー指示「1日3回のデプロイ上限は無くしてください」）`live/auto_release.py`・`live/ai_live.py` のデプロイの回数の上限（1 日 3 回）は無し。費用の上限（1 回の上限・1 日 n_daily_loss_usd）・残高の確認・停止スイッチ・limits.yaml に無いチェーンには出さないことは変わらない。（12-22 19:50 オーナー指示「paper 監視役は本番デプロイも私の許可なくできるように」）paper 判定役（paper-judge）は、単位ごとにオーナーの許可を待たずに本番に出してよい。やり方は、契約の中身を自分で確かめて `live/ai_reviewed.json` に確かめた内容を 1 件ずつ書いて push するまで（デプロイと送信は今までどおり `live/ai_live.py` だけが行う）。作った役が自分の単位を載せるのは不可。AI が直接署名・送金をしないこと、送る前の守り・費用と損失の上限・停止スイッチ・AUTO_RELEASE・limits.yaml に無いチェーンには出さないことは変わらない。
- （12-22 オーナー指示「許可されたチェーンの一覧は取り下げて。選択肢を狭めたくないのが意図です」「チェーン制限を解除して私が許可するから」）**本番に出すチェーンを一覧で絞らない。** 上の「limits.yaml に無いチェーンには出さない・何もしない」は取り消し。表（max_gas_gwei）は値のあるチェーンのガス価格の上限としてだけ使い、無いチェーンは 1 回（x_per_tx_usd）・1 日（n_daily_loss_usd）の金額の上限で守る。0 と書いたチェーンだけ出さない。変わらないもの：金額の上限・停止スイッチ・AUTO_RELEASE・残高の確認・送る直前の試算・閉じ込めの確認（換金できるお金の表 CASH に無いチェーンは確かめられないので、足すまで送らない）・AI が直接署名や送金をしないこと。
- （12-22 23:00 オーナー指示「費用と残高：…これは消して」）デプロイ費の上限（1 回・その日の損失との合計）と「残高は見積もりの 1.5 倍」は無し。送る取引の上限（1 回 x_per_tx_usd・1 日 n_daily_loss_usd）・全体の上限・停止スイッチ・AUTO_RELEASE は変わらない。失敗した同じデプロイは、その日は繰り返さない。
- （12-23 オーナー決定「デプロイ代を抑える案を採りますか → はい」、notes/proposals/2026-12-23-deploy-cost.md）**審査済み（live/ai_reviewed.json）でも、試算のプラス（positive_verified）か依頼が 1 回出るまでデプロイしない。** 時刻が決まっている単位（RAIN・vlCVX・Midnight・利息の清算の 6 単位）だけは先に置いてよい。判定役は載せるときに「デプロイ代が何日で戻るか」を書き、30 日を超えるものは載せない。作り手は、相手の受領書の残りが 1 件 0.05 ドル未満の市場には live/ を付けない。もう置いた契約の送信は変わらない。

## 2. 本番化の手順
- paper → 本番は `.claude/skills/live-release/SKILL.md` の手順だけで行う。AI ができるのは「本番用コードとテストの用意」「判定の記録」「オーナーへの提案」まで。
- 本番 bot は必ず次を満たす：1回の最大損失を保証する仕組み（リバートする取引、送る額の上限、ガス上限）を名指しできる／`live/gate.py` の関門を起動時に通る／停止スイッチで止まる。
- （12-16 06:30 から、19:27 オーナー指示で変更）作り手はまず機会カード（wiki `status/cards.json`）を型（`agents/templates/code/registry.json`）の設定 1 行に当てはめる（`agents/cardfill.py`、オンチェーンの確認と直前のブロックでの再現を通ったものだけ push）。**当てはまる型やカードが無いときも止まらず、市場の表（`status/markets.json`、清算者が少ない順・換金ルート付き）や稼ぎ手から、1 市場 1 単位の paper の unit.py を書いてよい（あいかわさんと同じく数を出す。根拠＝まねる相手は必ず書く）。** 読む文脈は `agents/context.md`、失敗の理由コードは `agents/failure_codes.md`。
- （12-16 19:13 オーナー指示「あいかわさんと全く同じようにして」）**チェーンは絞らない（07:45 の 3 チェーンへの絞り込みは取り消し）。** 進め方は notes/sources/aikawa-hibiki.md を写す（notes/2026-12-16-1915-aikawa-same.md）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。
- （12-16 06:40 オーナー指示）**bot 作成は Fable 5.2**（`agents_fable/run_builder.sh`、Anthropic API の claude-fable-5-2、鍵は Secrets Manager の ANTHROPIC_API_KEY、1 日の呼び出し上限 FABLE_MAX_CALLS_PER_DAY・既定 40）。Fable が答え始めると Codex・OpenRouter の作り手は自分で止まる。毎時の判定（Codex）は続ける。
- （12-24 オーナー指示「ANTHROPIC_API_KEY を登録した。上限になるまで稼ぎ手（モデルは fable）と全く同じ作業をさせて。その間 api じゃないほうの稼ぎ手（fable）は止めて。api がきれたら再開させて」）**稼ぎ手（API）**：`agents_fable/run_earner.sh`（qd-fable-earner、毎分・前の回が終わるまで重ねない）が、PC の稼ぎ手（`.claude/agents/earner.md`）と同じ仕事をサーバーの Claude Code で回す。稼ぎ手は権限の無い qdbot で動き、API の鍵は渡さない（`agents_fable/key_proxy.py` が受け渡す）。push は `agents_fable/publish.py` が確かめた bots/fb_*・notes/・requests/rpc/・tests/ だけ。費用の上限はオーナーが Anthropic の側で設定。止めるときはオーナーが `/etc/quantdesk/FABLE_EARNER_OFF` を置く。動いている間、PC の qd-builder-fable は止め、切れたら PC の見張り（qd-fable-api-watch）が戻す。
- （12-18 16:55 オーナー指示「dry run でガス代をひいてプラスになればいいですよ。でも sUSDX のようにとじこめられてしまうようなことは絶対ないようにして」）1A の候補は、本番と同じ取引の dry run（eth_call・試しの実行）の純益がガス代を引いてプラスなら足りる。ただし換金できないトークンが手元（KMS のアドレス・自分の契約）に残る取引は絶対に送らない：`live/ai_live.py` は送る直前に同じ取引を試しに動かし（eth_simulateV1、無ければ debug_traceCall）、換金できるお金（CASH：ラップした native・WETH・USDC・USDT・DAI）以外が増えるか、増えるお金の USD がガス代以下なら送らない。確かめられないときも送らない。清算の本番 bot（liq_flash_l2・liq_morpho_base）は、利益が残る借入の資産が CASH に無ければ送らない。新しい本番 bot も同じ守りを持つこと。
- 作った本人に採点させない：**作る側 = DeepSeek V4.1 Flash（`agents_ds/builder.py`、10分ごと、bots/ds_*）と Codex（`agents_cx/builder.py`、10分ごと（2・12・22…分）、bots/cx_*、2026-12-14 オーナー指示）**、**毎時の判定 = ChatGPT（`agents_gpt/judge.py`、毎時5分、Codex CLI をオーナーの ChatGPT Plus で使う。権限の無い qdbot・読み取り専用。2026-12-14 オーナー決定。Claude のトークン節約）**、**本番に出すかの最終判断・コードの修正 = Opus（改善ループ）**。cx_* は Codex が作るので Codex（ChatGPT 判定役）は判定せず Opus が判定する。ChatGPT・Opus の promote は本番の「検討」に進む条件にすぎない。

## 3. やらないこと（法律・倫理）
- 他人の取引への割り込み（サンドイッチ・フロントラン）、脆弱性やバグの悪用、オラクル操作、ミキサー・賭博・**予測市場**・制裁対象への関与（日本居住者には海外予測市場が賭博にあたる可能性。notes/sources/aikawa-hibiki.md）。
- （2026-12-14 オーナー指示で変更）速さ勝負は**捨てない**。ただし「勝てたか」を数字で測ってから判断する：paper では、機会を見つけた時刻・ブロックと、実際に取った取引のブロック・順番を比べて「先に出せていたか」を記録する（won_race / lost_race / unknown）。割り込み（サンドイッチ・フロントラン）は引き続き禁止。

## 4. 手法の原則（オーナー決定 2026-12-14）
- **0→1 をしない。自分で手法を発明しない。実際に稼いでいる主体から吸収する（盗む）。** 新しい単位には、まねた相手（notes/earners/ のノート・アドレス・関数）を必ず書く。根拠が無いものは作らない。
- **bot に共通ライブラリを持たせない。** 1つ直したら本番が連鎖で壊れるので、bot は自己完結。知見は文章で wiki（notes/）に書く。
- **良くなったかは数字で決める。変更の前後を必ず測る。** 変更には「前の値・後の値・比べた指標」を notes に残す。

## 5. 作り方
- DeepSeek が作った単位は `bots/ds_*`。権限の無い利用者 qdbot の別 runner（qd-runner-ds）で動き、AWS の認証情報・鍵に届かない。
- bot は自己完結（他の bot や quantdesk を import しない）。小さな bot は runner の単位（`bots/<name>/unit.py`、`runner/README.md`）で作る。
- RPC は中継経由（`http://127.0.0.1:8545/<live|paper|research>/<chain>`）だけ。live レーンは本番 bot だけが使う。
- 変更の前後を数字で比べる。知見は `notes/` に「仮説・測定・結論」で書く（サーバーが wiki に取り込む）。
- コミットの末尾に `Co-Authored-By` と `Claude-Session` の行。main への force push はしない。
