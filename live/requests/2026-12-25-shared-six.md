# 本番の記録：共有の実行契約の 6 単位（2026-12-25 15:00、paper-judge）
fb_liq_silo2_arb・fb_liq_venus_eth・fb_liq_revert_eth・fb_liq_fluid_eth・fb_liq_aave3_sonic・fb_liq_aave3_gnosis
- 損失の上限を守る仕組み：共有の実行契約（利益が minProfit に届かなければ全部取り消し）。元手なし。失うのはガス代だけで、1 回と 1 日の上限は live/limits.yaml。Ethereum の 3 単位は非公開の口だけに出す。
- 確かめた内容・採算・弱いところ：live/ai_reviewed.json の各単位。
- 入金待ち：sonic・gnosis（残高 0）。急ぐ理由は無い。
- 次の回に見るもの：status/ai_live.json（つながったか）と status/ai_live_sent.json（受領書の損益）。
