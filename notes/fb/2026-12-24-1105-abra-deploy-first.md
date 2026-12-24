# fb_liq_abra_weth_arb を、試算のプラスを待たずに先に置く（2026-12-24 11:05 JST、earner-pc）

- オーナー決定（12-24、会話）：「Abracadabra の清算 bot を、試算のプラスを待たずに先にデプロイしてよいですか？」→「いいよ」。この 1 単位だけ。
- 前 → 後：live/ai_live.py の DEPLOY_FIRST 2 単位 → 3 単位。runner の NO_COOL にも足した（毎ブロック見る）。
- 審査は判定役が 10:50 に済ませた（契約の sha256 866454eb… は今のファイルと一致）。デプロイは live/ai_live.py が行う（AUTO_RELEASE・停止スイッチ・残高の条件は今までどおり）。デプロイ代は判定役の見積もりで 約 0.05 ドル。
- 変わらないもの：送る直前の試算・閉じ込めの確認・1 回と 1 日の金額の上限。
- 次に見るもの：status/ai_live_deploy.txt と ai_live.json で置かれたか、成績表の runs と sec。
