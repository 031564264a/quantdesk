# gnosis-0xa4065c16：フラッシュの借り手（flash_aave_v3,flash_balancer_v2）

（2026-12-18 16:00 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 2026-12-18 15:31 JST 版の flash_borrowers。この回に自分で読んだ受領書なし）

- 台帳（読んだ数字）：借り手 0xa4065c1652450d27ffe26f5f12048fe1c11eb5dc。7 日 477 回・24 時間 0 回・活動 3 日・貸し手 2 種（flash_aave_v3,flash_balancer_v2）。証拠 0xfe40fe964dcfa278a69564abaad0fe02c2e83352f27ae65d5ec6035be1322e74
- 何をしているか：フラッシュローンを使う契約（輪の裁定か清算かは未確認）。主体：個人の bot（毎日・多数回）。速さ：回数勝負の疑い。元手：借りる（フラッシュ）。換金：未確認。
- チェーン：limits.yaml にある（max_gas_gwei あり）
- 判定：**保留（受領書の依頼 scout-20261218-1600-flash-gnosis-2。1 回の残りが 1 セント前後なら まねない）**
