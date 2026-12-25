# fb_liq_aave3_plasma（12-25 10:00 paper-judge が審査して載せた）

- 確かめた内容・根拠・版（sha256）・採算・弱いところ：live/ai_reviewed.json の fb_liq_aave3_plasma の行。
- 契約：自分の契約（live/Contract.sol）。試算のプラスか依頼が 1 回出たら置かれる。
- 1 回の最大損失：ガス代だけ（利益が minProfit に届かなければ全部取り消し）。1 回・1 日の金額の上限と停止スイッチは送る係が守る。
- 次に見るもの：wiki の status/ai_live.json（置かれたか・つながったか）と status/ai_live_sent.json（受領書の損益）。合計がマイナスになったら DISABLED を置いて外す。
