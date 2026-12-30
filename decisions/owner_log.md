# Owner decision log

| date | change | evidence | approved_by |
|---|---|---|---|
| 2026-12-14 07:33 JST | paper 5単位を停止：arb_paper_celo / arb_paper_ink / arb_paper_robinhood / atomic_arb_arb1 / keeper_probe_equilibria | notes/2026-12-14-0735-demote-5units.md（機会0〜1が続く、errors 増加） | owner |
| 2026-12-14 19:53 | ノミぽよの記事の型スキルを試す。だめならやめる | 型を agents/templates/ に置き作り手に回す。期限 2026-12-15 20:00、plausible 0 かつプラス 0 の型は停止。oracle-lag-perp は対象外 |
| 2026-12-14 20:23 | 本番の bot を動かす | オーナーが自分で Base に契約をデプロイ（0x9009cbd0…d981）し、承認ファイルを作り qd-live-liq-flash-l2 を起動（20:31、gate 通過、active）。Base のみ、上限 1 回 0.5・1 日 2・合計 10 ドル |
| 2026-12-15 06:04 | 本番に出す条件：paper の利益は推定でもよい | live-release 1A を改定：推定純益プラスが 1 回で候補、事前の eth_call 証拠は不要（送る直前に毎回試算）。guarantor（リバート）・上限・オーナーの承認と起動は変えない |
| 2026-12-15 06:20 | 無料で LLM を増やしたい | 作り手を OpenAI 互換の提供元に差し替え可能にし、無料 LLM の作り手（agents_free、10 分ごと :05）を用意。鍵（GEMINI_API_KEY・GROQ_API_KEY・OPENROUTER_API_KEY）はオーナーが Secrets Manager に入れる。鍵が無ければ何もしない |
| 2026-12-15 19:30 | 清算を禁止しない、記事どおりまねる。雛形があっても既存の利益が出ている bot をまねる | P38 の禁止を解除（DeepSeek・Codex の builder、objective）。new_unit はまねる相手のアドレスと証拠の取引を必須に |
| 2026-12-15 19:34 | 利益を最優先。大手の活発な市場でも拾える利益は拾い切る | liq_flash_l2 の見送り判断を実ガスに・余裕 0.01、Morpho Base の本番用 bot（liq_morpho_base）を用意（デプロイ・起動はオーナー） |
| 2026-12-15 19:46 | Morpho の本番 bot を動かす | オーナーが Base に MorphoLiquidator をデプロイ（0x44b58423…19c4）し、qd-live-liq-morpho-base を起動（gate 通過、active）。liq_flash_l2 も再起動（小口も拾う変更） |

## 2026-12-15 20:58 DeepSeek（API）の課金をやめる
- オーナー：「deepseek もうクレジット払いたくないから無料で bot 作成するようにして」「LLM じゃないほうの deepseek ね。LLM はこのまま進めて」
- 対応：agents_ds/run_builder.sh を有料の DeepSeek API から手元 PC の Ollama（deepseek-r1:8b、config/local_llm.yaml）に切り替え。PC に届かなければ作らない（有料に戻さない）。
  builder.py は /api/chat（num_ctx 24576、format json）に対応し、手元用に稼ぎ手の記録を 4 件に絞る。Codex の作り手（ChatGPT Plus の定額）はそのまま。

## 2026-12-15 21:43 手元 LLM に bot を作らせない
- オーナー：「llm に bot は作らせないで」
- 対応：agents_ds/run_builder.sh を冒頭で終了させる（作り手 agents_ds は停止。有料 DeepSeek API にも戻さない）。手元 LLM はラベル付けなどの worker だけ続ける。作り手は Codex だけ。

## 2026-12-15 21:51 OpenRouter を作り手に加える・手元 LLM は作らない
- オーナー：「OpenRouter も bot 作成に参加するようにしてください。pc の llm は作らせないでください」
- 対応：agents_free/run_builder.sh の OpenRouter の回は、その時点で無料（:free）の DeepSeek を自動で選ぶ（無ければ無料の大きいモデル）。無料枠（1 日 50 回）に収めるため 30 分に 1 回・1 周。
  鍵はオーナーが Secrets Manager quantdesk/rpc に OPENROUTER_API_KEY として入れる（AI は鍵を扱わない）。手元 LLM の作り手（agents_ds）は停止のまま。

## 2026-12-15 21:52 複数の有名な無料 AI に作らせる
- オーナー：「api いれました。複数の無料 ai が作るようにしてくれますか？有名な無料 ai だけにしてください」
- 対応：OpenRouter の無料モデルのうち DeepSeek・Meta Llama・Qwen・Google Gemma・OpenAI gpt-oss・Mistral の大きいもの（〜9B・蒸留版を除く）を提供元ごとに1つ選び、30 分ごとに順番に使う。ログの llm 欄は openrouter:<提供元>。

## 2026-12-15 21:57 作り手を連続で回す
- オーナー：「なんのために時間空けてますか？何かを待ってますか？待ってないなら bot 作成連続ですぐにやってください」
- 何も待っていなかった（OpenRouter の 30 分間隔は無料枠 1 日 50 回に収めるため、Codex の 10 分間隔は過去の設定）。
- 対応：Codex と無料 AI（OpenRouter）の作り手を毎分起動にし、前の回が動いていれば flock で抜ける（実質、終わったらすぐ次）。
  OpenRouter は無料枠を使い切ったら（HTTP 429）その UTC 日（日本時間 9:00 まで）休む。Codex の 1 時間の新規上限 18→60。
  残した安全装置：空きメモリ 800MB、ds_ の単位 400 個まで、ds の 1 時間の新規 40。

## 2026-12-16 〜 2026-12-30
- この間の決定の多くは CLAUDE.md に、日付と言葉つきで書いてある。CLAUDE.md に無いもの：
  - 12-22「利益が出た時点で本番デプロイして」、12-25「審査をすぐ進めるようにして」（.claude/agents/paper-judge.md）
  - 12-22「速さを競わない方法を優先するように」、12-24 作る前のふるいの承認（.claude/agents/earner.md の優先順）
  - 12-26「paperと本番このbot以外一旦全部止めて良いよ」「専用の入り口は本番でいいです」（live/only_units.txt）
  - 12-29「はい」＝Moonwell の値段の更新の直前から送る（live/ai_live.py の PLACE_AHEAD）、12-29 定期の作業を止める
  - 12-30「利益が1ドルでも出るなら本番に出すことに優先してほしいです」（notes/2026-12-30-0010-which-bots-run.md）

## 2026-12-31 前の決定 4 つを「見込みの票が通った単位だけ」に当てる
- 質問（要約しない写し）：「前のご指示の「数を出す」「全チェーンに当てる」「審査待ちを毎回 5 本審査する」「審査が通れば利益が出ていなくても置く」を、利益の見込みを測って条件を通った bot だけに当てる形に変えてよいですか？（いま動いている 33 本はそのままです）」
- オーナー：「はい、変えていいです」
- 対応：CLAUDE.md 6 章。置くところは文だけでなくコードでも守る（live/ai_live.py・live/auto_release.py の no_ticket）。票は bots/<単位>/prospect.json、確かめる道具は tools/prospect.py。
- 4 つ目「審査が通れば利益が出ていなくても置く」の範囲の読み方：1 つずつ許可をもらった「先に置いてよい」単位（12-23 の時刻が決まっている 6 単位、12-24 の fb_liq_abra_weth_arb、12-24 14:00 の会話の AI が選んだ単位）のうち、まだ置いていないものも含めた。いま票が要るのは止めてある単位だけで、動いている単位の動きは変わらない。
- 変えていないもの：動いている 33 本、試算でプラスが出た単位を本番に出すこと、もう置いた契約の送信、金額の上限、停止スイッチ、AUTO_RELEASE、審査、送る前の守り、「1 ドル未満でも損しないなら取る」。
- 確かめる日と数字：2027-01-14（CLAUDE.md 6 章）。
