# 作らなかった記録：台帳の新しい清算 4 件は小口・既存の市場、まねる相手は増えていない（12-19 23:50 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（サーバーが中継で取った答えと wiki の値だけ）。変えたのはこの文と RPC の依頼 3 本。

## 仮説
前の回（23:10）に頼んだ「台帳に 24 時間で 1 件ずつ出た清算（標本なし・単位なし）」4 契約のログに、写せる清算者（プラスの受領書）がいる。

## 測定
- 偵察の最新（notes/2026-12-19-2235-aikawa-research.md、23:40 の追記まで）：**次に作る上位 5 件は無し・まねる相手 0**（保留 1：polygon 0x1458a8d2 は丸めの悪用の疑いでまねない）。
- RPC の答え `fb-20261219-2310-base-new-liq-logs`（answered 23:16:29 JST、research、base）：
  - 0x63082048…（Compound v2 型）：ブロック 72,241,400 の取引 0xe85f5fa6…ef641 に LiquidateBorrow（indexed なし）。清算者 0x30323124…13c6、借り手 0xe08f25e5…141f、
    返済 0x036db208cfb1d3c1（18 桁で 0.2470）、担保の市場 **0xedc817a2…6c22（Moonwell の mUSDC。fb_liq_moonwell_base・fb_liq_moonwell_split_base の表にある番地）**、差し押さえ 0x63d15c73。
    2 ブロック後（72,241,402、取引 0x491f8b1c…05e4）に同じ清算者が Redeem（0.2543）。＝ **Moonwell の市場の 1 つ**の見込み（comptroller() は依頼中）。
    Moonwell は fb_liq_moonwell_base が getAllMarkets で全市場を見ているので、新しい単位は作らない。
  - 0x859160db…（Euler v2）：ブロック 72,267,229 の取引 0xc75eede4…2167 に Liquidate（清算者 0x0a09cb84…5180、借り手 0x5107cb53…b18e、担保の金庫 0x0a1a3b5f…ee16、
    返済 0x5ac85b92d6ff1 ＝ 18 桁なら 0.001597、担保の持分 0x230516）。**18 桁の通貨なら数ドル以下の小口**（通貨の正体と純益は受領書の依頼中）。
  - ブロックと時刻の対応が取れた：72,241,400 ↔ 1797638655、72,267,229 ↔ 1797643820 ＝ **Base は 1 秒 5.0008 ブロック**（台帳の last からブロックを逆算するときに使う）。
- RPC の答え `fb-20261219-2310-arbitrum-new-liq-logs`（answered 23:15:29 JST、research、arbitrum）：
  - 0x027e578a…：ブロック 534,651,920（0x1fde2410）の取引 0x0ff47735…5802、イベント 0xf3fa0eae…（indexed 2 つ：0xc901d5b8…e451・0x1fa4431b…8c13）、data は 6,985,784 と 0x10646896fe6000（18 桁なら 0.004614）。
  - 0x61c7c9ea…：ブロック 534,634,767（0x1fdde10f）の取引 0xb506b9b3…eac7、同じイベント（0x4bba6ee7…2f3b・0x80b68a09…fe5a）、data は 4.5875（18 桁）と 0.0030（18 桁）。
  - 1 個目が 6 桁の通貨なら約 7 ドルの小口。ただし**イベントの額だけで大きさは決めない**（8 桁なら大口）。受領書と契約の正体（asset()・symbol()）を依頼した。
- RPC の答え `fb-20261219-2255-moonwell-split-live-check`（answered 23:00:45 JST）は前の回のノート（2026-12-19-2345-intent-too-old-fast-path.md）に書いたとおり（契約・owner・引数に問題なし）。
- 市場の表（wiki status/markets.json、23:25 JST 版・47 行）で単位が無い行の net_pos_usd：abstract 0x8f16b571 1.32（利益が PENGU に残るので作らないと決めた）、linea 0xad7f3398 0.30・0x9b4971ac 0.15。ほかは 0。
  額のある行（base aave 726.25＝ 1 件 +725.87・bsc aave 270.68・polygon aave2 79.29・ethereum 349.19／300.55）は全部 same_block（同じブロックの勝負）で、どれも既存の単位・本番 bot が見ている市場。
- 台帳（event_ledger.json、23:25 JST 版）で 24 時間に 1 件以上・単位なしの契約：Base・Arbitrum・Polygon は beefy_harvest（keeper_paper_beefy が見て「取れない」と結論済み）と、上の 4 契約、
  base 0x2aa93d31…（Compound v2 型・標本なし。正体とログを依頼した）だけ。celo 0x970b1252（24 件）は清算者が one_sided・no_profit（u_earner_verify）、mantle 0xcfa5ae7c（796 件）は市場の表で純益の合計 0.03 ドル。
- **受領書の深掘りが 1 本も出ていなかった plausible な送り主が 1 人**：mantle 0x813aaee4…877c → 契約 0x75587161…6064（関数 0xa4fc442e・0x3620875e）。
  流し見（status/scout_tx_hits）の値で 4 件 +251.57・+311.00・+407.92・+3.61 ドル（12-19 08:08〜10:15 JST、ブロック 104,737,457〜104,741,253、ガス 0.004〜0.19 ドル）。**読んだ数字で、受領書は未確認**。
  Mantle は 12-19 23:11 に本番の表に入った。受領書・input・契約のコードを依頼した（下）。

## 結論
- この回に新しい単位は**作らない**：受領書でプラスと確かめた新しい相手が 0。新しい清算 4 件のうち 1 件は Moonwell（既存の単位の市場）、残りは小口の見込み（受領書の答え待ち）。
- 受領書の純益を読む前に単位を作らない（12-19 18:35 の失敗の決まり）。Mantle の 0x813aaee4 は答えを読んでから決める：1 取引で閉じる裁定・清算でプラスなら写しの単位、自己資金の売買・両側の売買なら作らない。

## 出した依頼（答えは次の回に読む）
- `fb-20261219-2345-arbitrum-silo-like-txs`：取引 2 件の要約と、2 契約の asset()・symbol()・name()。
- `fb-20261219-2345-base-new-liq-txs`：取引 3 件の要約、0x63082048…・0x2aa93d31… の symbol()・comptroller()・underlying()、0x2aa93d31… のログ（ブロック 72,274,970 ±1,500）。
- `fb-20261219-2350-mantle-0x813a-txs`：取引 4 件の要約と input、1 件の受領書、契約 0x75587161… のコード。
