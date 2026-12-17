# 12-17 14:05 あいかわさんと同じ方法での稼ぎ手調査（オーナー指示「サブエージェント opus に、あいかわさんと同じ方法で調査をさせてください」）

方法：notes/sources/aikawa-hibiki.md・notes/2026-12-16-1915-aikawa-same.md・notes/2026-12-16-1425-event-first.md・notes/2026-12-16-1405-earner-verify-all.md の通り。
手口を考え出さない。プロトコルのイベント（清算・harvest）から始めて、実際に稼いだ主体を受領書の「受け取り − 支払い − ガス」で確かめ、換金ルート・元手・速さを読んで、bot がまねられる形で書く。1 件でもプラスなら証拠。チェーンを広く。

## 仮説
1. u_liq_missed の 24 時間の表（84 市場・20 チェーン）には、「5 分以上たってから取られた清算でプラスのもの」（遅くても取れた）が残っている。これは速さの要らない、まねやすい稼ぎ。
2. 遅い清算者の多くはフラッシュローンもスワップも使わない「自己資金で直接呼んで担保を持つ」形。スワップの損（SwapShort）で見送る私たちの bot が取れない分を取っている。
3. u_liq_missed が表に出していない Morpho の小さなチェーン（flare・hyperevm・katana・robinhood・worldchain）にも稼ぎ手がいる。

## 測定（どこから取ったか）
- **私（Opus）はこのセッションで受領書を 1 件も読み直していない。** 砂場から公開 RPC（mainnet.base.org、arb1.arbitrum.io、eth.llamarpc.com、rpc.ankr.com、1rpc.io）へは接続拒否。ブロックエクスプローラーも WebFetch では開けなかった（検索結果に出た URL しか開けない）。
- 「サーバー測定」：wiki status/markets.json（u_liq_missed、12-17 14:00 JST の 24 時間）。証拠の取引の受領書から、サーバーが純益・時間区分（same_block／0 秒＋／12 秒＋／60 秒＋／>300 秒）・フラッシュの借り元・スワップのプール・残ったトークンを読んだもの。証拠は市場ごとに最大 3 件、ルートの例は清算者ごとに 2 件。
- 「読んだ」：Dune の Morpho チームの公開クエリ 4216704 の保存済み結果（11-08〜11-12 の 3,000 件、押収 − 返済、Morpho API の価格、ガス抜き）。Dune のアカウントは読み取り専用でクエリを実行できないため、他の公開クエリの保存結果は多くが期限切れで読めなかった。
- 市場の表で時間区分が分かった 101 件のうち：same_block 51、>300 秒 37、0 秒＋ 4、60 秒＋ 2、12 秒＋ 1 など。**>300 秒でプラス（0.05 ドル以上）は 19 件**。

## 順位表（まねる価値の順。遅くても取れて、まだ無いものを上に）
| # | チェーン | 市場 | 稼ぎ手 | 証拠 | 1 回の純益 | 1 日 | 速さ | 換金 | 元手 | quantdesk | 数字の出どころ | ノート |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | sei（＋base） | Compound v2 フォーク cToken 0xd1e6a6…（＋Moonwell mUSDC） | EOA 0xb8bca973… | 0x95b34d9f…・0xfc57f19b… | +3.34〜6.19 | 約 10 | **>300 秒** | 換金しない（押収 cToken を保持） | 自己資金 33〜62 USDC | **無い** | サーバー測定 | earners/2026-12-17-sei-0xb8bca973.md |
| 2 | gnosis | Aave 系 Pool 0xfb9b49… | 0x10497611…（送信 0x5c5baf14…） | 0xbd46fe90… | +26.70（1 取引で 2 件） | 26.7 | **>300 秒** | スワップ無し | 自己資金 267 USDC | **無い** | サーバー測定 | earners/2026-12-17-gnosis-0x10497611.md |
| 3 | ethereum | Morpho Blue | EOA 0x0869aedc… | 0x912747f2…・0x2b4b38f0…・0x9ddd0fdc… | +1.9〜2.8 | 約 7〜10（6 回） | **>300 秒** | スワップ無し・担保保持 | 自己資金 | 一部（cx_morpho_eth_dust_mirror が証拠待ちで止まっている） | サーバー測定 | earners/2026-12-17-ethereum-0x0869aedc.md |
| 4 | mantle | Aave v3 | 0xb17ac940…（速い）・0x9efe2255…（遅い） | 0x9f04e1fc…・0x09ede339… | +0.09〜3.99 | 5.1 | 0 秒＋／>300 秒 | Aave フラッシュ → v3 0x8fb12e95… → v3 0x36f66548… | フラッシュ／自己資金 | **無い**（targets.json に mantle 無し） | サーバー測定 | earners/2026-12-17-mantle-aave-0xb17ac940-0x9efe2255.md |
| 5 | flare | Morpho FXRP・stXRP・WFLR / USD₮0 | 0xabcacd2d…・0x1ccf37f2… | 0x234dbf89…・0xc23784ab… ほか | +1〜545（総額） | 不明（4 日で 15 件） | 不明 | 未読 | 未読 | paper のみ（hilif は model_only） | 読んだ | earners/2026-12-17-flare-morpho-0xabcacd2d-0x1ccf37f2.md |
| 6 | base | Morpho Blue | 0xb0a7dec8…・0xba277aa7…・0x4e40123f…・0xbfd2b1f2… | 0x6ea275f0…・0xa9fa02b7… ほか | +0.06〜935.6 | 約 1,100 | 0xbfd2b1f2 は >300 秒、他は不明 | 換金しない（担保を持つ） | 自己資金（大） | 無い（本番 liq_morpho_base はフラッシュ＋スワップ） | サーバー測定 | earners/2026-12-17-base-morpho-ownfunds.md |
| 7 | arbitrum | Morpho Arbitrum | 0xb1c7571c… | 0x51e25c28… | +1.60 | 1.6 | **>300 秒** | スワップ無し | 自己資金 | paper のみ | サーバー測定 | earners/2026-12-17-arbitrum-0xb1c7571c.md |
| 8 | hyperevm | Morpho WHYPE・kHYPE | 0x0a9657cb… | 0x7250206e…・0x6c84155a… ほか | +1〜383（総額） | 不明（4 日で 5 件・931） | 不明 | 未読 | 未読 | paper のみ | 読んだ | earners/2026-12-17-hyperevm-morpho-0x0a9657cb.md |
| 9 | ethereum・arbitrum | Compound v2 フォーク（YFI）・Aave 系フォーク | 送信者 0xfe836081… | 0x930db483…・0xbfc410ce…・0xe5c02bab… | +0.05〜0.27 | 0.44 | 12 秒〜>300 秒 | Morpho フラッシュ → v3 1〜2 段 | フラッシュ | 無い | サーバー測定 | earners/2026-12-17-multichain-0xfe836081.md |
| 10 | scroll | Aave v3 | 0x167cb476… | 0xdf1c244b…・0xac40f419… | +15.6〜61.2 | 76.8 | 同じブロック〜0 秒＋ | Aave フラッシュ → v2 0x814a23b0… | フラッシュ | 型あり（targets に scroll）・本番外 | サーバー測定 | earners/2026-12-17-scroll-0x167cb476.md |
| 11 | avalanche | Aave v3 | 0x2c08916e… | 0x971338ae…・0x3edb9820… | +72〜126 | 198 | 同じブロック | Balancer フラッシュ → v3 0xff0855a9… | フラッシュ | 型あり・本番外 | サーバー測定 | earners/2026-12-17-avalanche-0x2c08916e.md |
| 12 | polygon | Aave v3 | 0x36f611e6…・0x46d9e7b0… | 0x0dba8c9e…・0x66e120e9…・0xf8c2123a… | +33〜140 | 約 220 | 同じブロック | Aave フラッシュ → v3 2 段（WBTC→USDC.e→USDT） | フラッシュ／自己資金 | 無い（targets に polygon 無し） | サーバー測定 | earners/2026-12-17-polygon-aave-0x36f611e6-0x46d9e7b0.md |
| 13 | katana・robinhood | Morpho LLTV 62.5% | 0x5725fa5c…・0xf200edff… | 0xebea7ebe…・0xb5868976… | +12〜13（総額） | 不明 | 不明 | 未読 | 未読 | paper のみ | 読んだ（katana は価格の誤りの疑い） | earners/2026-12-17-katana-robinhood-morpho-small.md |
| 14 | 多チェーン | Morpho | 0x5ac9bc14…（既存ノートの追記） | 0x14f0a698… ほか | 0.03〜114（総額） | — | 不明 | 未読 | 未読 | 既存の結論（単独では取れない） | 読んだ | earners/2026-12-17-multichain-0x5ac9bc14-update.md |

ほかに表で見えた >300 秒のプラス（ノートは作らず、額が小さい）：base Moonwell 0x3a7a7c39…（+0.62、Morpho フラッシュ＋v4、fb_liq_moonwell_base の範囲）、ethereum cToken 0xf8e5b9… の 0xcb794305…（+0.18）、base cToken 0x628ff6… の 0x04be92e7…（+0.14、Morpho フラッシュ＋v3 0x72ab388e…）、arbitrum Aave 系 0xef4a21… の 0xe279904b…（+0.09、Balancer）、arbitrum Aave v3 の EOA 0x9c38a83d…（+0.09、Pool を直接・WETH を保持）。

## 取れない・まねない記録（重複探索を防ぐ）
- **Beefy の harvest（base）**：keeper_paper_beefy の best_net 130 ドル・108〜126 ドルの見込みは、見積もりの時点で `execution reverted 0x26c87876`（呼び出しの制限の疑い）。取られたのは 45 分・2.7 時間後だが、取ったのは主に Beefy 自身の 0x03d9964f…（base 503 件中 180 件）。sim_ratio_last 0.00024。**まねる相手としては根拠が弱い**（受領書で一般の主体が callReward を受け取った例を見つけるまで作らない）。
- **BSC Compound v2 フォーク（comp2_bsc_0xfd5840 など 6 市場）の「清算者」0x08707932…**：送信者が毎回違い、呼び出し先 0x21b7d28b… を通る。プロトコル側の Liquidator 契約である可能性が高い（未確認）。個人の稼ぎ手として数えない。
- **共通の清算契約（selector 0x4317ca01）**：base 0x583dcfef…・arbitrum 0x8ad1ae9d…・ink 0x3efbabe0…・bsc 0x21b7d28b… を、多数の別々の送信者（0x1a19a7ef…・0xfcd31651…・0x11e89279… など）が使う。大口の同じブロックの清算の大半（morpho_base 4,291 ドル・2,520 ドル、aave_base 626 ドル）はこの形。速さ勝負なので後回し。
- **worldchain Morpho WLD/USDC**：4 日で 380 件だが 286 件は 0x5fd52383… の総額 0.14 ドル（塵）。0x5ac9bc14… が残りを取っている。

## 結論
- 仮説 1：正しい。>300 秒でプラスの清算が 24 時間で 19 件あり、市場別では gnosis 26.69・morpho_ethereum 9.74・sei 9.55・moonwell 2.41・arbitrum morpho 1.60 ドル。額は小さいが、競争相手 1〜2 者、速さ不要。
- 仮説 2：正しい。>300 秒の上位 4 者（sei 0xb8bca973・gnosis 0x10497611・ethereum 0x0869aedc・arbitrum 0xb1c7571c）はどれも**フラッシュ無し・スワップ無し**。自己資金で直接呼び、担保（cToken を含む）を持つ。私たちの bot はフラッシュ＋スワップの型だけなので、この形の単位が無い。
- 仮説 3：一部正しい（読んだ数字のみ）。flare・hyperevm に数百ドル級の清算がある（11 月の急落時）。受領書でガス後の純益と換金ルートを確かめるまで「確かめた稼ぎ手」とは言えない。
- 限界：このセッションでは RPC に届かず、受領書の読み直し・速さの測り直しはしていない。サーバー測定の値を写しただけ。次の確かめは server 側（u_earner_verify・u_copy_replay）で上の証拠ハッシュを読むこと。

## 次に作る 5 つ（作り手に渡す「まねる相手」）
1. **sei の Compound v2 フォーク（cToken 0xd1e6a6f58a29f64ab2365947acb53efeb6cc05e0）の遅い清算**。まねる相手：EOA 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c、証拠 0x95b34d9f15c89cf0b8c3fac0747eb17b9ff16787d1eb085876fb9b09a811b0f5（+6.19、>300 秒）。形：自己資金の USDC で liquidateBorrow（0xf5e3c462）、押収 cToken を redeem。paper でまず「shortfall のまま 5 分以上残る額」。
2. **gnosis の Aave 系 Pool 0xfb9b496519fca8473fba1af0850b6b8f476bfdb3 の遅い清算**。まねる相手：0x10497611ee6524d75fc45e3739f472f83e282ad5、証拠 0xbd46fe904b5fce22fb0cccd6c32c3916342e7cd5cbb5609cdd7cf03d52f0820f（+26.70、>300 秒）。最初に担保 0xd3dff217818b4f33eb38a243158fbed2bbb029d3 が自由に移せるか確かめる（移せなければ「取れない」と記録）。
3. **Morpho Ethereum の遅い小口清算（cx_morpho_eth_dust_mirror の続き）**。まねる相手：EOA 0x0869aedc6d553d13af3d217b574e30901b075034、証拠 0x912747f2f582409e2a6bb10bcd5ade026dfab18e118a1f7be568d5eb16253891・0x2b4b38f084a07c6b0f68c11ab34d4cc3a21c6a2314cb1385dbe83944397f25b7・0x9ddd0fdcefbe0a61a608cebceafda7aa864e95ffa17f1c5365153de78373890a（各 +1.9〜2.8、>300 秒）。単位は「evidence_pending」で止まっているので、このハッシュを入れる。本番は Ethereum の max_gas_gwei 0 のためオーナー判断。
4. **Mantle の Aave v3 を liq_flash_l2 の targets に 1 行足す**。まねる相手：0xb17ac94078cc90b9a0571b43945e2c279d264054、証拠 0x9f04e1fc43098f48aba205fac8d5fa12f60fdcf8c942f0a2562b82c9b9832dbb（+3.99）。ルート：Aave フラッシュ（Pool 0x458f293454fe0d67ec0655f3672301301dd51422）→ v3 0x8fb12e957edbefd0105857fef675d621c8629a71 → v3 0x36f66548cda219c6fc037037cee063b9f28b13ef。清算者 2 者のみ。本番に出すには limits.yaml に mantle（オーナー）。
5. **Morpho の「自己資金で担保を持つ」清算の paper（base から）**。まねる相手：EOA 0xb0a7dec8513a8025a16bb7fd529c6208b07a01f9（0x6ea275f0c8eaa6d210f693b18e13ea274b3b7ec2207010c7ffe3706495495464 +68.47・0x6acfe4aa8dc8e5d2b40643dc1a3cc1eacfb8df24e872a8e7b3dc208680296376 +84.98）と EOA 0xbfd2b1f2c0d46f1057b0089fafd37a1f40e9fa34（>300 秒）。liq_morpho_base の試算で SwapShort になった清算を「担保を持つなら」で数え直す。本番には自己資金が要る（オーナー判断）。

後で測る値：上の各単位の sim_ok・sim_positive・won_race/lost_race、「>300 秒残った清算」の件数と額（前の値＝今日の表：gnosis 26.69・morpho_ethereum 9.74・sei 9.55 ドル/24h）。
