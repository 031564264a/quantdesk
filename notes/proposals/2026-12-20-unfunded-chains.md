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
