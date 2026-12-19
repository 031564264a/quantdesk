# mantle-0x5d521b4f：フラッシュの借り手（flash_aave_v3,flash_uniswap_v3）

（2026-12-18 16:00 JST、Opus 定期の偵察・PC。入力 wiki status/event_ledger.json 2026-12-18 15:31 JST 版の flash_borrowers。この回に自分で読んだ受領書なし）

- 台帳（読んだ数字）：借り手 0x5d521b4fdaf119fecfdf5b89cdff04c471b5fd88。7 日 70 回・24 時間 27 回・活動 2 日・貸し手 2 種（flash_aave_v3,flash_uniswap_v3）。証拠 0xeda7b5d6f8cc57e1af95cc7f2222e05271ea747cbd9ea904c12b1540044d7198
- 何をしているか：フラッシュローンを使う契約（輪の裁定か清算かは未確認）。主体：個人の bot（毎日・多数回）。速さ：回数勝負の疑い。元手：借りる（フラッシュ）。換金：未確認。
- チェーン：limits.yaml に無い（本番は今は不可）
- 判定：**保留（受領書の依頼 scout-20261218-1600-flash-mantle。1 回の残りが 1 セント前後なら まねない）**

- 同じ相手の受領書ノート（u_earner_verify が読む）：[earners/mantle-0x5d521b4f.md](../earners/mantle-0x5d521b4f.md)（整理役 12-19）
