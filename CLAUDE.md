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
- （12-23 オーナー決定「デプロイ代を抑える案を採りますか → はい」、notes/proposals/2026-12-23-deploy-cost.md）**審査済み（live/ai_reviewed.json）でも、試算のプラス（positive_verified）か依頼が 1 回出るまでデプロイしない。** 時刻が決まっている単位（RAIN・vlCVX・Midnight・利息の清算の 6 単位）だけは先に置いてよい。（12-24 11:00 オーナー決定「いいよ」）fb_liq_abra_weth_arb も、この 1 単位だけ先に置いてよい（プラスが出るのは割れた瞬間だけのため）。（12-24 14:00 オーナー指示「あなたが全て判断してデプロイして」）会話の AI が選んだ審査済みの単位も先に置いてよい（`live/ai_live.py` の PLACE_AHEAD。一覧と選んだ理由・費用は notes/2026-12-24-1400-place-ahead.md。未審査の単位は載せない。14:40「ガスの残高は後で出すので条件にしない」）。（12-24 14:40 オーナー指示「審査がまだなやつは審査をするようにしてください」）判定役は、live/ があって未審査の単位を、試算のプラスを待たずに毎回 5 本まで審査する（通らないものは理由を書く）。判定役は載せるときに「デプロイ代が何日で戻るか」を書き、30 日を超えるものは載せない。作り手は、相手の受領書の残りが 1 件 0.05 ドル未満の市場には live/ を付けない。もう置いた契約の送信は変わらない。（12-24 オーナー決定「利益の一部をブロックの作り手に払う契約を、本番に出してよいですか？ → はい」）契約の中で、minProfit を通った後の利益からだけ、block.coinbase に払う契約は本番に出してよい（取り消しなら何も払わないこと、残りは全部 owner に戻ること）。審査・採算 30 日・送る前の守り・金額の上限は変わらない。
- （12-24 オーナー決定「Arc のお金の数え方の提案を送る係に入れますか → はい」、notes/proposals/2026-12-24-arc-cash-counting.md）Arc は USDC がガスの通貨で、同じお金の動きが 2 つの番地のログに出る。`live/ai_live.py` は Arc では写し（0xffff…fffe。残高で見る方法では native の増減）だけを 1 回数え、ERC20 の USDC の分は数えない。両方に出たとき・値段が取れないとき・USDC 以外が残るときは送らない。ほかの守り（金額の上限・停止スイッチ・AUTO_RELEASE・審査）は変わらない。Arc のガス代の入金はオーナーだけが行う。

- （12-24 オーナー指示「『1市場＝1 bot＝1契約』じゃなくていいですよ。私が許可します。複数掛け持つようにしてください」「2 で」）**共有の実行契約**（`live/shared/Executor.sol`、使い方は `live/shared/README.md`）：チェーンごとに 1 つだけ置き、live.yaml に `shared: executor` と書いた単位は、自分の契約を置かずに手順だけを渡す（デプロイはチェーンごとに最初の 1 回）。判定役が中身を確かめて `live/ai_reviewed.json` の `_shared_executor` に今の版の sha256 を書くまで、置かれない・使われない（作った役が載せるのは不可）。共有の単位の審査の相手は unit.py。変わらないもの：run は owner だけ・利益が minProfit 増えなければ取り消し・送る前の試算と閉じ込めの確認・金額の上限・停止スイッチ・AUTO_RELEASE・AI が直接署名や送金をしないこと。bot のコードは今までどおり自己完結（共通ライブラリは持たない）。

- （12-24 オーナー指示「審査が通ったら、paper で利益が出なくてもデプロイしてください」）審査済み（live/ai_reviewed.json）の `shared: executor` の単位は、試算のプラスを待たずに、そのチェーンの共有の契約を置いてよい（チェーンごとに 1 回。2 本目からはつなぐだけで費用 0）。未審査の単位と、自分の Contract.sol を持つ単位は今までどおり（プラスか依頼が 1 回出るまで置かない）。送る前の守り・金額の上限・停止スイッチ・AUTO_RELEASE は変わらない。

## 2. 本番化の手順
- paper → 本番は `.claude/skills/live-release/SKILL.md` の手順だけで行う。AI ができるのは「本番用コードとテストの用意」「判定の記録」「オーナーへの提案」まで。
- 本番 bot は必ず次を満たす：1回の最大損失を保証する仕組み（リバートする取引、送る額の上限、ガス上限）を名指しできる／`live/gate.py` の関門を起動時に通る／停止スイッチで止まる。
- （12-16 06:30 から、19:27 オーナー指示で変更）作り手はまず機会カード（wiki `status/cards.json`）を型（`agents/templates/code/registry.json`）の設定 1 行に当てはめる（`agents/cardfill.py`、オンチェーンの確認と直前のブロックでの再現を通ったものだけ push）。**当てはまる型やカードが無いときも止まらず、市場の表（`status/markets.json`、清算者が少ない順・換金ルート付き）や稼ぎ手から、1 市場 1 単位の paper の unit.py を書いてよい（あいかわさんと同じく数を出す。根拠＝まねる相手は必ず書く）。** 読む文脈は `agents/context.md`、失敗の理由コードは `agents/failure_codes.md`。
- （12-16 19:13 オーナー指示「あいかわさんと全く同じようにして」）**チェーンは絞らない（07:45 の 3 チェーンへの絞り込みは取り消し）。** 進め方は notes/sources/aikawa-hibiki.md を写す（notes/2026-12-16-1915-aikawa-same.md）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。
- （12-16 06:40 オーナー指示）**bot 作成は Fable 5.2**（`agents_fable/run_builder.sh`、Anthropic API の claude-fable-5-2、鍵は Secrets Manager の ANTHROPIC_API_KEY、1 日の呼び出し上限 FABLE_MAX_CALLS_PER_DAY・既定 40）。Fable が答え始めると Codex・OpenRouter の作り手は自分で止まる。毎時の判定（Codex）は続ける。
- （12-24 オーナー指示「ANTHROPIC_API_KEY を登録した。上限になるまで稼ぎ手（モデルは fable）と全く同じ作業をさせて。その間 api じゃないほうの稼ぎ手（fable）は止めて。api がきれたら再開させて」）**稼ぎ手（API）**：`agents_fable/run_earner.sh`（qd-fable-earner、毎分・前の回が終わるまで重ねない）が、PC の稼ぎ手（`.claude/agents/earner.md`）と同じ仕事をサーバーの Claude Code で回す。稼ぎ手は権限の無い qdbot で動き、API の鍵は渡さない（`agents_fable/key_proxy.py` が受け渡す）。push は `agents_fable/publish.py` が確かめた bots/fb_*・notes/・requests/rpc/・tests/ だけ。費用の上限はオーナーが Anthropic の側で設定。止めるときはオーナーが `/etc/quantdesk/FABLE_EARNER_OFF` を置く。動いている間、PC の qd-builder-fable は止め、切れたら PC の見張り（qd-fable-api-watch）が戻す。（12-24 オーナー指示「情報を全てこっちに連携」「pc の方の稼ぎ手に引き継いで」「キリのいいところで切り替え」）回の終わりに、最後の報告・main に出せなかったコミット・コミット前の作業を wiki の `status/fable_earner_handover/` に出し、PC の稼ぎ手（earner-fable-pc）が続きをやる（`.claude/agents/earner.md`）。リポジトリに `agents_fable/EARNER_PAUSE` を置くと、走っている回が終わった所で休み（記録に paused）、消すと再開する。
- （12-18 16:55 オーナー指示「dry run でガス代をひいてプラスになればいいですよ。でも sUSDX のようにとじこめられてしまうようなことは絶対ないようにして」）1A の候補は、本番と同じ取引の dry run（eth_call・試しの実行）の純益がガス代を引いてプラスなら足りる。ただし換金できないトークンが手元（KMS のアドレス・自分の契約）に残る取引は絶対に送らない：`live/ai_live.py` は送る直前に同じ取引を試しに動かし（eth_simulateV1、無ければ debug_traceCall）、換金できるお金（CASH：ラップした native・WETH・USDC・USDT・DAI）以外が増えるか、増えるお金の USD がガス代以下なら送らない。確かめられないときも送らない。清算の本番 bot（liq_flash_l2・liq_morpho_base）は、利益が残る借入の資産が CASH に無ければ送らない。新しい本番 bot も同じ守りを持つこと。
- 作った本人に採点させない：**作る側 = DeepSeek V4.1 Flash（`agents_ds/builder.py`、10分ごと、bots/ds_*）と Codex（`agents_cx/builder.py`、10分ごと（2・12・22…分）、bots/cx_*、2026-12-14 オーナー指示）**、**毎時の判定 = ChatGPT（`agents_gpt/judge.py`、毎時5分、Codex CLI をオーナーの ChatGPT Plus で使う。権限の無い qdbot・読み取り専用。2026-12-14 オーナー決定。Claude のトークン節約）**、**本番に出すかの最終判断・コードの修正 = Opus（改善ループ）**。cx_* は Codex が作るので Codex（ChatGPT 判定役）は判定せず Opus が判定する。ChatGPT・Opus の promote は本番の「検討」に進む条件にすぎない。

## 3. やらないこと（法律・倫理）
- 他人の取引への割り込み（サンドイッチ・フロントラン）、脆弱性やバグの悪用、オラクル操作、ミキサー・賭博・**予測市場**・制裁対象への関与（日本居住者には海外予測市場が賭博にあたる可能性。notes/sources/aikawa-hibiki.md）。
- （2026-12-14 オーナー指示で変更）速さ勝負は**捨てない**。ただし「勝てたか」を数字で測ってから判断する：paper では、機会を見つけた時刻・ブロックと、実際に取った取引のブロック・順番を比べて「先に出せていたか」を記録する（won_race / lost_race / unknown）。割り込み（サンドイッチ・フロントラン）は引き続き禁止。

## 4. 手法の原則（オーナー決定 2026-12-14）
- **0→1 をしない。自分で手法を発明しない。実際に稼いでいる主体から吸収する（盗む）。** 新しい単位には、まねた相手（notes/earners/ のノート・アドレス・関数）を必ず書く。根拠が無いものは作らない。
- **bot に共通ライブラリを持たせない。** 1つ直したら本番が連鎖で壊れるので、bot は自己完結。知見は文章で wiki（notes/）に書く。
- **良くなったかは数字で決める。変更の前後を必ず測る。** 変更には「前の値・後の値・比べた指標」を notes に残す。

- （12-26 オーナー指示「元手ゼロ・持ち続けないを撤回します。元手はまずは50ドル」）**自分のお金で払う型・担保をしばらく持つ型も作ってよい。** 元手は全部の合計で 50 ドルまで（同時に持っている額の合計。ガス代と 1 日・全体の上限は別で、今までどおり）。変わらないもの：**閉じ込めは絶対に作らない**（12-18 オーナー指示。持つ前に、現金に戻す道＝売り場か償還を名指しし、その道の試算が通ること。戻す道が無い・許可が要る・確かめられない担保は取らない）、金額の上限・停止スイッチ・AUTO_RELEASE・審査、入金と資金の移動はオーナーだけ。送る係（`live/ai_live.py`）は、持つ型の守りが入って審査を通るまで、今までどおり換金できるお金以外が残る取引を送らない（それまでは paper だけ）。
- （12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」）**まねた型は、同じ仕組み（本家・フォーク）がある全部のチェーンに当てる。** 表は `notes/coverage/type_by_chain.md`（`tools/type_by_chain.py`）。稼ぎ手は「単位 無し」の行を金額の大きい順に埋める。行き先のチェーンに勝者がまだいないことは、作らない理由にならない。

## 5. 作り方
- DeepSeek が作った単位は `bots/ds_*`。権限の無い利用者 qdbot の別 runner（qd-runner-ds）で動き、AWS の認証情報・鍵に届かない。
- bot は自己完結（他の bot や quantdesk を import しない）。小さな bot は runner の単位（`bots/<name>/unit.py`、`runner/README.md`）で作る。
- RPC は中継経由（`http://127.0.0.1:8545/<live|paper|research>/<chain>`）だけ。live レーンは本番 bot だけが使う。
- 変更の前後を数字で比べる。知見は `notes/` に「仮説・測定・結論」で書く（サーバーが wiki に取り込む）。
- （12-31 オーナー指示「今後なんだけど、サーバーの15分の同期を待つんじゃなくてすぐ再起動して同期して確かめるようにしてすべてのことをね」）**push したら、その場で確かめて終わる。** サーバーは 15 秒ごとに main を見て、すぐ取り込み、コードが変わったサービスだけを入れ直し、単位を読み直し、続けてデプロイと記録を行う（`deploy/qd-pull.sh`）。push した役は `python tools/after_push.py` を動かし、入った版・入れ直したサービス・エラーの有無を見てから「終わった」と言う（「次の同期で入る」で終わらない）。本番 bot と送る係の入れ直しの条件（AUTO_RELEASE があり停止スイッチが無い・起動前の関門）と、00:00 UTC の前後（日本時間 8:40〜9:01）は休むことは変わらない。
- コミットの末尾に `Co-Authored-By` と `Claude-Session` の行。main への force push はしない。

## 6. 進め方（12-30 オーナー指示「抜本的な問題や構造上の問題やプロセスの進め方、自己改善ループの組み方やアプローチの方法に問題があれば修正するようにしてください」「全てに対して懐疑的になって」）
- 全員、まず `agents/process.md`（進め方）を読む。理由と数字は notes/2026-12-30-0300-structural-diagnosis.md。
- 目的の数字は 2 つだけ：**手取り**（wiki `status/pnl.json` の net_cash_usd）と、**取れたはずの額**（相手の取引で測った、自分の遅れ・上限・残高でも残る分）。作った本数・仕分けた件数・paper の試算の合計は成果に数えない。
- **新しい単位は、見込みの票（`bots/<単位>/prospect.json`）が `python tools/prospect.py` を通ってから作る。** 票に書くのは、相手の取引で測った「取れる状態が続いた秒」・自分の遅れ・取れる額・根拠の取引 3 件以上。相手が稼いでいることだけでは通らない。月の見込みが 30 ドルに届かないものは、見張りだけにする。
- 票を通る候補が無い回は、作らずに終えてよい。
- 直す・速くする作業は、先に「増えうる額の上限」を 1 行書く。上限が費用より小さい作業はしない。
- 方針を変えるときは「確かめる日と数字」を付ける。
- **前の決定と当たる所（オーナーに確認中）**：定期の作業はオーナーの指示（12-29）で止めてある。動かし直す前に、次の 4 つをどうするかをオーナーに確かめる。2 章の「数を出す」、4 章の「まねた型は全部のチェーンに当てる（勝者がまだいないことは作らない理由にならない）」、1 章の「未審査の単位は毎回 5 本審査する」「審査済みの共有の単位は paper のプラスを待たずに置く」。この 4 つは、票が build の単位だけに当てる形にする提案。
