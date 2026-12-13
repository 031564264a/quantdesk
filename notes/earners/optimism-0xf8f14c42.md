# optimism 0xf8f14c427485d26d2ec1b36edaeb171e36bd7ec3（scout: ds_scout_dex_swap_optimism、2026-12-14 08:51 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：14 回、推定利益 0.0023 ドル、平均ガス代 1.8e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x0ad64de7c41b9b77d3fd9087252ed486f7680eee0e1f4ef0b88a5f204fdd109b, 0xae11ff523729344bf3e9442dadc7df87603ab89579b4331b917cc6f832a55b64, 0x2174ea3b2e98fc738333824f99f8a3602b48e3c78789ed0f999c2df56bf9780b
- 出典：DeepSeek の scout 単位の自動記録（判定役 Opus が確かめる前の数字）
