# optimism 0x4a5da0df5a1522111c2bfe4ef6333d83f2338338（scout: ds_scout_dex_swap_optimism、2026-12-16 14:30 JST 更新）

- 手口：同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）（呼び出し先 None）
- 直近24時間：2 回、推定利益 16.5906 ドル、平均ガス代 1.3e-05 ドル
- 速さ勝負：unknown
- 証拠の取引：0x4e61ce8db83438793f3d22a90c0111e92e9f4435eae795f5774af36c6d179fb6, 0x799e061dc8cb682b92899791a1c8aa759789394d830cdd1b3559d3c9575ed6d7
- 出典：scout 単位 ds_scout_dex_swap_optimism の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）
