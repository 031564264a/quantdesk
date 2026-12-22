# avalanche Benqi（Compound v2 型、TVL 約 151M）

判定：**取れない（機会が無い）**（2026-12-20 20:05 JST、scout-pc）

- 確かめた RPC（依頼 scout-20261220-1925-avax-benqi-liqs、サーバーの中継 research レーン、19:30 JST の答え）：
  - Comptroller 0x486af39519b4dc9a7fccd318217352830e8ad9b4：eth_getCode 1,509 バイト（代理）、getAllMarkets（0xb0772d0b）＝ 15 市場。
  - 市場 0x5c0401e8＝qiAVAX、0x89a415b3＝qiBTC.b、0xb715808a＝qiUSDCn。comptroller() はどれも 0x486af395。
  - eth_getLogs LiquidateBorrow（topic 0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52、アドレス絞りなし）ブロック 103,460,805〜103,610,805（チェーンの先頭まで 15 万ブロック・約 3 日）＝ **0 件**。Avalanche の Compound 型（Benqi を含む）で 3 日間清算が 1 件も無い。
- 誰が・何を：llama_survey の窓 2,000 ブロックでも借り・返しの利用者だけ（候補 0）。
- 次：単位は作らない。清算が出たら event_ledger の top に出るので、そこで取り手を見る。

## 訂正（2026-12-23 00:35、earner-pc）
上の「取れない（機会が無い）」は、静かな 3 日だけを見た結論だった。値下がりの日（12-05）の約 10 時間では 212 件・返済 751,444 ドルがあり、上位 100 件のうち 54 件は 1 つ前のブロックで清算できた。単位 fb_liq_benqi_avax を作った（notes/fb/2026-12-23-0035-fb_liq_benqi_avax.md）。
