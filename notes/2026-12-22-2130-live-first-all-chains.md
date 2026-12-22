# 全チェーンで本番の RPC を paper より優先する（12-22 オーナー指示）

- 測定（前、21:00 の relay_stats。呼び出しと待ちの回数）：live は polygon 2,193/1,155・arbitrum 3,270/1,151・base 12,010/498・bsc 7,809/107・ethereum 2,256/52・avalanche 4,224/30・ink 4,125/12・optimism と scroll は 0。paper は base 22,387/14,483・bsc 14,468/2,075・polygon 11,935/2,111・hyperevm 4,795/1,907。
- 原因：本番に取り分があったのは rps 15 以上の 1 本（chainstack_base）だけで、ほかは早い者勝ちだった。呼び出しは paper のほうが多く、本番が待たされていた。base_public・eth_public・dRPC は本番に使えなかった。
- 直し：
  1. 本番が直前 10 秒に使ったチェーンでは、本番も使う提供元の毎秒の窓の 4 割を本番に残す（全提供元）。
  2. 本番が空きを待っている間は、本番も使う提供元を paper・research に渡さない（待たせる。paper 専用の提供元は使える）。
  3. eth_public・base_public と、limits.yaml にあるチェーンの dRPC を本番にも使う。
  4. 本番と同じ bot の試し打ち（liq_flash_l2・liq_morpho_base）は、本番が動いている市場だけ 1 秒ごと。本番が止まれば元の速さに戻る。
- 提供元ごとの live_share の設定（21:04 に入れたもの）は、この共通の決まりに置き換えた。
- 結論：サーバーでの後の値は未測定。比べる指標は live の待ちの割合と、paper の待ち・断りの増え方。hyperevm は使える提供元が 3 本（合計 毎秒 9 回）しか無く、この直しでは速くならない。
