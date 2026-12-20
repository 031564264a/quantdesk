# 残高 0 のチェーン（Avalanche・BSC・HyperEVM）に入金するか（研究 12-20 17:00）

## 仮説
`status/ai_live.json`（12-20 16:30 JST）で、Opus が確かめた単位のうち 5 つが `deposit_needed（残高 $0.0000）` で止まっている。
入金（ガス代だけ）すれば、これらの市場の清算を取れて最大値が上がるかもしれない。

| 単位 | チェーン | 市場（event_ledger の source） | 清算 7 日 | 24 時間 |
|---|---|---|---|---|
| fb_liq_aave2_avax | avalanche | 0x4f01aed1（Aave v2） | 8 | 0 |
| fb_liq_aavefork_avax_b702 | avalanche | 0xb702ce18 | 1 | 0 |
| fb_liq_aavefork_bsc_cb06 | bsc | 0xcb0620b1 | 10 | 0 |
| fb_liq_hyperlend_hyperevm | hyperevm | 0x00a89d7a | 10 | 2 |
| fb_liq_euler_hyperevm_f9bb | hyperevm | 0xf9bb65e1（Euler v2） | 12 | 2 |

（event_ledger 12-20 16:24 JST。合計 7 日で 41 件、1 日約 6 件。）

## 測定（サーバーの値。status/runner.scoreboard.json の board）
| 単位 | 回数 | opportunities | est_net_usd | positive | 主な失敗 |
|---|---|---|---|---|---|
| fb_liq_aave2_avax | 7,527 | 0 | 0.0 | 0 | no_opportunity 7,499・rpc_denied 522 |
| fb_liq_aavefork_avax_b702 | 3,926 | 0 | 0.0 | 0 | 借り手 4 人のみ |
| fb_liq_aavefork_bsc_cb06 | 4,089 | 0 | 0.0 | 0 | rpc_denied 1,387・provider_window 266 |
| fb_liq_hyperlend_hyperevm | 4,091 | 0 | 0.0 | 0 | rpc_denied 1,071・rpc_range 142 |
| fb_liq_euler_hyperevm_f9bb | 2,887 | 0 | 0.0 | 0 | race_lost 4 |

- 5 単位とも paper で試算がプラスになった回は 0 回。清算は起きている（7 日 41 件）が、paper は 1 件も「取れる」と見ていない。
- HyperEVM の 2 単位と BSC は rpc_denied が 26〜34%（見張りの穴）。Euler は 4 回 race_lost（見えたが遅かった）。
- 入金しても、今の paper の値では期待効果は 0 ドル。

## 結論
- **今は入金を提案しない**（費用は各チェーン数ドルのガス代でも、paper の期待値 0）。
- 先に「取り逃した 41 件はいくらだったか」を確かめる。RPC の依頼 `researcher-20261220-1700-unfunded-liq-{avalanche,bsc,hyperevm}`（7 日ぶんの LiquidationCall と Euler の 1 件の取引の要約）。答えは未確認（答え待ち）。
- 1 件あたりの清算ボーナスが ガス代＋手数料 を明らかに上回り、かつ CASH（WAVAX・WBNB・USDC・USDT 等）で受け取れる件が 1 日 1 件以上あれば、入金の提案に変える。

## 入金を提案に変える条件・費用の見込み
- 費用：各チェーンのガス代の分だけ（目安：Avalanche・BSC・HyperEVM で各 5 ドル程度、合計約 15 ドル。デプロイ代込み、未確認）。入金・ブリッジはオーナーだけが行う。
- 期待効果：RPC の答えで 1 日の清算ボーナス（CASH で受け取れるもの）×取れる割合。取れる割合は Euler の race_lost を見るまで 0 と置く。
- やめる条件：答えで 1 件あたりのボーナスが 1 ドル未満、または全部が既存の 1 人の清算者（top_share 1.0）に同じブロックで取られているなら、入金しない。
- 測り方：入金した場合は ai_live_sent.json の送信数・gas_usd と受け取った CASH を 7 日比べる。

## 別件（live-ops への申し送り）
`status/ai_live_sent.json` の 12-20 12:40 の送信（fb_liq_moonwell_split_base、tx 0xcb0ea751…）は「純益 0.0006 ドル」に対しガス 0.0117 ドルで送られている。CLAUDE.md 2 章の「増えるお金の USD がガス代以下なら送らない」に当たるように見える（研究役では直さない。未確認：純益の表記がガス後かどうか）。

## 追記 研究 12-20 18:45：RPC の答え（researcher-20261220-1700-unfunded-liq-*、16:45 JST 回答）
3 本とも 300,000 ブロックで打ち切り（partial_to_block あり）。読めた範囲だけで集計。ボーナス＝担保の量 − 負債の量（同じ値の安定通貨どうしのときだけドルで書く。それ以外は未確認）。

| チェーン・市場 | 読めた範囲 | 件数 | 確かめた中身（tx） | ボーナス（総額、手数料前） |
|---|---|---|---|---|
| avalanche Aave v2 0x4f01aed1 | blk 103,319,012〜（約 300k） | 3 | DAI.e 負債 → USDC.e/DAI.e 担保：2.00→2.10（0x670c8187）・25.33→26.61（0x04949313）・5.32→5.59（0xac257867） | 約 1.65 ドル（3 件計） |
| avalanche 0xb702ce18 | 同 | 1 | WAVAX→WAVAX 0.650→0.715（0xf24d984b） | 0.065 WAVAX（ドルは未確認） |
| bsc 0xcb0620b1 | blk 0x8555180〜0x859e55f（12-17 14:03〜、0.45 秒/ブロックで約 37 時間） | 2 | USDC→USDC 178.36→191.20（0x0fdd82cf、清算者 0xb5371bbe）・FDUSD→USDC 1.44→1.54（0x6107462c、0x0cc26940） | 約 12.94 ドル |
| hyperevm HyperLend 0x00a89d7a | 12-14 22:10〜12-17 02:58 | 8 | 大きいのは 1 件：USDC 負債 1,573.65 → 担保 0x9fdbda0a 4,341,428（8 桁）（0xf1ee11de、清算者 0xe2d4f0d5、12-17 00:39）。残り 7 件は負債 0.0007〜3.1 WHYPE 等の小口 | 大口 1 件はボーナス率未確認（Aave 型の 5〜10% なら約 80〜160 ドル）。小口は計数ドル以下（未確認） |
| hyperevm Euler 0xf9bb65e1 | tx 1 件 | 1 | 0x4d482ef5：清算者 0xe40f7de1 → 契約 0x57685c9d、契約の手元 +7.06 USDC、gas 1,015,053・ガス代 0.0839 HYPE | 7.06 USDC − ガス 0.084 HYPE |

### 読み取り
- Avalanche は 7 日近くで総額 2 ドル前後：**入金しない**（やめる条件「1 件 1 ドル未満」にほぼ当たる）。
- BSC は 37 時間で約 13 ドル（ほぼ 1 件の USDC→USDC、売る手間なし）。7 日 10 件なら週 15〜60 ドル程度（未確認、外挿）。清算者は 2 人以上でばらけている（top_liquidators 0x1d6f76b3×2・0x0cc26940・0xb5371bbe）。
- HyperEVM HyperLend は大口が 3.5 日に 1 件。Euler は 1 人（top_share 1.0）が 1 件 7 ドル。paper の Euler は race_lost 4（見えたが遅い）。
- ただし paper の 3 単位は **始まってからの清算を 1 件も「取れる」と見ていない**：hyperlend は unhealthy_accounts 4 を全部 skipped（dust_skipped 30）・rpc_denied 1,071/4,150、bsc は rpc_denied 1,387/4,148・provider_window 266、race_cum は unknown のみ（hyperlend 2・bsc 4）。上の大口（12-17 00:39・14:03）は paper の開始（runs 約 4,150 回から 12-17 夕方と推定、未確認）より前で、比べられない。

### 結論（変更）
- **入金は今も提案しない。** 市場に取り逃しはある（BSC・HyperEVM）が、paper の勝ち数が 0（won 0・lost 4・unknown 6）で、入金しても取れる割合の根拠が無い。
- 先に費用 0 の見張りの穴（BSC・HyperEVM の rpc_denied 26〜34%）を減らすのが先（作り手・live-ops の仕事。研究役では直さない）。
- 残りの範囲と大口 2 件の取引の要約を `researcher-20261220-1845-unfunded-liq2-{bsc,hyperevm}` で依頼（答え待ち）。
- 入金を提案に変える条件：paper で BSC か HyperEVM の単位が 1 件でも won_race、または positive が出たとき。費用はガス代のみ各数ドル（BNB・HYPE、未確認）。

## 追記 研究 12-20 20:00：RPC の答え（researcher-20261220-1845-unfunded-liq2-*、17:45 JST 回答）
- 残りの範囲の LiquidationCall は **読めなかった**：BSC は「log range 5000 needs more than 40 chunks of 100」（BSC の提供元の上限が 100 ブロック）、HyperEVM は 29 チャンク目（blk 0x33b5a00）で「execution aborted (timeout = 5s)」、最後の 3 チャンク（0x33da3f0〜0x33dddba）は 0 件。→ 件数は未確認のまま。
- BSC 大口 0x0fdd82cf（blk 139,813,975）：清算者の契約 0xb5371bbe の手元 +0.15410 USDC・**+0.029279 WBNB**、ガス代 0.0000626 BNB（gas 626,060）。純益 ≒ 0.029 WBNB＋0.15 USDC（ドルは BNB の値段次第、未確認）。
- HyperEVM 大口 0xf1ee11de（blk 54,064,689）：清算者 0xe2d4f0d5 の手元 **+4.4536 WHYPE**（0x5555…）、ガス代 0.00149 HYPE（gas 1,084,816）。前回の「80〜160 ドル」の見込みと桁は合う（HYPE の値段は未確認）。
- 結論は変えない（入金は提案しない）。BSC は本番 bot が市場の借り手を 3 人しか知らない（backfill が 20 秒切れ）ことが分かったので、費用 0 の直しを [live-bsc-backfill](2026-12-20-live-bsc-backfill.md) に書いた。BSC の残りの範囲の数え直しは、4,000 ブロックずつ 70 本以上の依頼になるので出さない（scout が同じ割り方で Euler を読んでいる、6ecacd219）。
