# fb_liq_moonwell_op（12-20 19:35 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（サーバーが中継の research レーンで答えた値だけ）。

## 仮説
台帳（status/event_ledger.json）で Optimism の Compound v2 型の市場（Moonwell OP）の LiquidateBorrow が 7 日で約 870 件あるのに、bots/・live/bots に単位が 1 つも無い（grep 0 件）。
1 取引で閉じてガス後プラスの清算者がいれば、fb_liq_moonwell_base の写し（契約は 1 字も違わない）で同じ機会を試算できる。

## 測定（RPC の答え）
- fb-20261220-1925-op-moonwell-liqs（答え 19:15 JST）：
  - 0x3fe782c2 の comptroller() = 0xca889f40aae37fff165bccf69aef1e82b5c511b9、getAllMarkets() 14 市場（0x8e08617b mUSDC・0x3fe782c2 mDAI・0xb4104c02・0xa3a53899・0x9fc345a2 など）。
  - 証拠 0x976078363f2859c55423dd97e38d1570fcc532208215b51e95518b76aea898ff（ブロック 161,079,075、status 1、gasUsed 929,353、ガス代 0.00262812 ETH＝単価 2.83 gwei）：
    送り主 0x79d486fb → 契約 0x2cc9f528（関数 0x7b20eaeb）。借金 DAI 124.6096 を返し、mUSDC を受け取り USDC 133.0002 に redeem、USDC 124.5716 → USDT（v3 0xa73c628e）→ DAI（Curve 0x1337bedc）。
    契約に USDC +8.428593・DAI +0.0048（mUSDC −45,089,347＝約 0.01 USDC）。ETH 1,548 ドル（成績表 fb_liq_moonwell_base の eth_usd）でガス約 4.07 ドル → **約 +4.36 ドル**。
    markets.json の net_usd 8.376 はガスをほぼ引いていない（他人の利益なので自分の est_net_usd には数えない）。
  - 7 日の LiquidateBorrow の eth_getLogs は **403（API key is not allowed to access blockchain）**で読めなかった＝清算者の数と速さの分布は未確認。
- fb-20261220-1930-op-addrs（答え 19:16 JST）：Morpho 0xce95afbb・Aave v3 Pool 0x794a6135・Uniswap v3 工場 0x1f98431c・Velodrome v2 工場 0xf1046053・Slipstream 工場 0xcc0bddb7・Multicall3 にコードあり。
  0xa73c628e は工場 0x1f98431c の USDC/USDT fee 100。WETH・USDC・DAI・USDT の symbol 一致。

## 結論
- 作った：bots/fb_liq_moonwell_op（paper、30 秒ごと）。.tmpw/gen_moonwell_op.py で fb_liq_moonwell_base から写し、置き換えは 1 つずつ数を確かめた。変えたのはチェーンの定数・相手・「依頼（intents）は同じ借り手の同じ機会で 1 回だけ」。
- live/ も同じ契約（chains: [optimism]、Morpho 0xce95afbb・Aave 0x794a6135・WETH 0x4200…0006）。live/ai_reviewed.json には載せない（paper でプラスが出てから関門が決める）。
- 心配：相手は単価 2.83 gwei で同じブロックを取りにいく速さ勝負。30 秒おきでは lost_race が多いはず（race_cum で測る）。Optimism の eth_getLogs が paper レーンでも 403 なら借り手が集まらない（成績表の fail_kind の rpc_denied・borrowers で見る）。
- 次に見る：成績表 runner_ds.scoreboard.json の fb_liq_moonwell_op の markets（14 のはず）・evidence_markets_match・borrowers・shortfall_accounts・race_cum・fail_kind。
