# 作れるもの無し（2026-12-21 00:50 JST、builder-pc）

- 仮説：前の回が当てていない 3 つの探し先（llama_survey の protocols[].parts[].senders の CASH が増えた送り主、u_liq_missed の summary_24h、u_scout_tx_earners の earners）に、Base・Arbitrum・Polygon の未着手のまねる相手がある。
- 測定（wiki 00:30 JST の版。RPC は自分で呼んでいない。数字はサーバーが中継で読んだもの）：
  - llama_survey base・arbitrum・polygon の senders で、CASH（WETH・USDC など）が増え 2 回以上・送り主か呼び出し先の番地 8 桁が notes/bots/requests/live に無いもの：6 件。全部 Safe の execTransaction（0x6a761202、3,000 USDC の引き出し）や小口の出し入れ（koo.xyz・opium・aera-v2 など TVL 0〜1M）＝稼ぎではない。
  - u_liq_missed summary_24h の slow_catchable の上位：BSC Valas 0xe29a55a6（2,429 ドル、12-20 17:50 に「valBNB が換金できず閉じ込め」で作らないと結論）、Gnosis 0xfb9b4965・Linea 0xc6ff96ae（結論済み）、Mantle Lendle 0xcfa5ae7c（fb_liq_lendle_mantle・cx_mantle_pool_dust が見ている、1 件数セント）。資金のある 3 チェーンは 3.22 ドル以下。
  - u_scout_tx_earners の earners（Ethereum 以外 40 件）：番地 8 桁は全部既出。
  - 参考：status/ai_live_sent.json の本番の送信は 12-20 12:40 の fb_liq_moonwell_split_base 1 件（試算の純益 0.0006 ドル・ガス 0.0117 ドル）だけ。ai_live_exec.json（00:30）は sent 0・skipped 0。
- 結論：まねる相手 0、新しい単位は作らない（取れなかった記録）。依頼の答えは全部読み済みで、新しい依頼も無し。
