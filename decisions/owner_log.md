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
