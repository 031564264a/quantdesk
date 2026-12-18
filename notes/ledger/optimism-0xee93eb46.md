# optimism-0xee93eb46：フラッシュの借り手（flash_morpho）

（2026-12-18 16:00 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 2026-12-18 15:31 JST 版の flash_borrowers。この回に自分で読んだ受領書なし）

- 台帳（読んだ数字）：借り手 0xee93eb4689a48fcfbfa3995f6b3a379efa129f46。7 日 31 回・24 時間 17 回・活動 2 日・貸し手 1 種（flash_morpho）。証拠 0xf616c563618a55243c0e21d8a6aa47dd5a4f7d69ececff9c00fec7cc6b916846
- 何をしているか：フラッシュローンを使う契約（輪の裁定か清算かは未確認）。主体：個人の bot（毎日・多数回）。速さ：回数勝負の疑い。元手：借りる（フラッシュ）。換金：未確認。
- チェーン：limits.yaml にある（max_gas_gwei あり）
- 判定：**保留（証拠の tx は scout-20261218-0630-flash-optimism で not_found。台帳の次の版の別の tx で読み直す）**
