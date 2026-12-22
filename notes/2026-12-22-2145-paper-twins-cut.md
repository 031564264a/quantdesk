# 本番と重複している paper を減らす（12-22 オーナー指示）

- 測定（前、21:15）：サーバーの CPU 185%（上限 200%）、loadavg 19。このうち重複している paper は liq_flash の試し打ち 18.1%・morpho の試し打ち 7.2%・fast_aave_small 5.3%・fast_morpho_base 約 0.7%。中継（59.8%）にも、この 4 つの呼び出しの分が入っている。
- 直し：
  - 止めた：qd-bot-liq-morpho-dryrun・qd-bot-fast-morpho-base（本番 liq_morpho_base と同じ市場。本番に渡すものは無い）。
  - 一覧作りだけにした：liq_flash_l2 の試し打ち。14 市場すべてを本番も見ている。本番は借り手の一覧をここから受け取っているので止めない。10 分ごとの見直しと取られた清算の数えは続ける。本番が 10 分止まれば元の動きに戻る。
  - 減らした：fast_aave_small は本番と同じ 8 チェーンを外し、gnosis・linea・sonic・celo・mantle・soneium だけにする。
- 残した：bots/fb_* の本番の単位（paper の回がそのまま本番の依頼を出すので重複ではない）、arb_cycle_polygon の試し打ち（本番が動いていないので重複ではない。成績は 1,572 万回の試算でプラス 0）。
- 失うもの：この市場の試し打ちの sim_positive・won/lost。本番の stats_send と count_lost で見る。
- 結論：サーバーでの後の値は未測定。比べる指標は CPU の合計・中継の CPU・paper の呼び出し数・live の待ち。本番の見張り（watching・seeded_from_dryrun）が減っていないことも見る。
