# arbitrum-0xd2cc30cb：フラッシュの借り手（flash_aave_v3）

（2026-12-18 16:00 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 2026-12-18 15:31 JST 版の flash_borrowers。この回に自分で読んだ受領書なし）

- 台帳（読んだ数字）：借り手 0xd2cc30cb0e77b80a34b879ccb6da67799e4ecd83。7 日 106 回・24 時間 39 回・活動 2 日・貸し手 1 種（flash_aave_v3）。証拠 0x33c493f382ec93a3c3fe8bf5e5a56b249c68c7705115802b67d14ab3557c7163
- 何をしているか：フラッシュローンを使う契約（輪の裁定か清算かは未確認）。主体：個人の bot（毎日・多数回）。速さ：回数勝負の疑い。元手：借りる（フラッシュ）。換金：未確認。
- チェーン：limits.yaml にある（max_gas_gwei あり）
- 判定：**保留（受領書の依頼 scout-20261218-1600-flash-arbitrum。1 回の残りが 1 セント前後なら まねない）**
