# Ethereum のガス価格の上限を 2 → 5 gwei にした（12-25、paper-judge。オーナーが会話で「はい」）

- 変えたもの：live/limits.yaml の max_gas_gwei の ethereum。**前 2 → 後 5**。1 回 5 ドル・1 日 20 ドル・全体 150 ドルの上限は変えていない。
- 理由：12-26 00:00 JST の Midnight（Ethereum）で、基本料金が 2 gwei を超えると、利益が 200 ドルでも送れない（notes/proposals/2026-12-25-midnight-gas-tonight.md）。
- 実際に送れる値段（live/ai_live.py の private_fee の式で計算。80 万ガス × 1.05、ETH 1,546 ドル）：
  - 1 回 5 ドルの上限で 約 3.8 gwei まで（5 gwei には届かない）。
  - 残高 0.00226 ETH（12-25 01:30 の読み取り）のままなら、**約 2.7 gwei まで**。
- Midnight だけでなく、Ethereum に送るほかの本番 bot と、契約を置く時の値段にも効く。
- 効いたかを見る数字：status/ai_live_exec.json の見送りの理由（「ガス代が利益か上限を超える」が減るか、「残高不足」に変わるか）と、status/ai_live_sent.json の Ethereum の受領書の損益。結果は未測定。
