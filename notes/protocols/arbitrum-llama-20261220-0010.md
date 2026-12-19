# Arbitrum の DefiLlama 調査：349〜408 行（12-20 00:10 JST、scout-pc）

出どころ：wiki 00:05 版 status/llama_survey/arbitrum.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。1,081 行のうち 408 行まで）。ここでは RPC を呼んでいない。前の表（289〜348 行）は arbitrum-llama-20261219-2355.md。TVL は 2,804〜841 ドルの帯。

| 行 | プロトコル | 判定 | 根拠 |
|---|---|---|---|
| 5 行 | Rubicon（2,452 ドル・読んだ取引 3）・Koo.xyz（1,831・20）・Primex Finance（1,791・3）・Giza（906・2）・Rigoblock（890・2） | 取れない（取り手なし） | no_candidate。Koo.xyz は 0x47183ba0 が 0xa18b67e1 の関数 0xc45681bb を 18 回呼ぶだけ（トークンの出入り無し＝係の更新）。Rubicon・Primex は 1inch（0x11111112…）経由の利用者 0x2cbbdc07、Giza は Safe の execTransaction（0x6a761202）、Rigoblock は 1 回の売買 |
| 29 行 | TermMax・ZigZag・Factor・Bunni・Single Finance・Lynx・YLDR・OpenLeverage・Clober V1・QiDao・Mint Club V2 ほか | 取れない（動きなし） | no_logs（アドレスはあるが直近の窓にイベント無し） |
| 20 行 | MIND Games・Waterfall Finance・DSU Money・UniDex・Sumer.money・MUFEX・Wise Lending V2・Aevo Perps ほか | 取れない（読めていない） | adapter_unreadable |
| 3 行 | Pickle・xWin Finance（no_contract_on_chain）・WeDeFin（no_address） | 取れない（読めていない） | アドレスが無い・コードが無い |
| 3 行 | Biribi・Common・Arizal Exchange | 触らない（法律） | legal_no_touch |

結論：349〜408 行（60 行）は読んだ取引 30・候補 0、まねる相手はいない。Arbitrum は 408/1,081 行。前の帯で多かった no_contract_on_chain は 43/60 → 2/60 に減り、no_logs 29・adapter_unreadable 20 が主（TVL 3,000 ドル未満で動きが無い）。
