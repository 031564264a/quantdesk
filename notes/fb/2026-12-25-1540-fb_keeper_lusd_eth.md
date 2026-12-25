# fb_keeper_lusd_eth：Liquity v1 の本家（Ethereum、LUSD）の清算を呼ぶ報酬（元手なし。2026-12-25 15:40 JST、earner-fable-pc）

**本番の純益は増えていない（paper の単位。待っている出来事はまだ起きていない）。**

## 仮説
型 × チェーンの表（notes/coverage/type_by_chain.md）は「Liquity V1 ＠ Ethereum（預かり 約 1.05 億ドル）」を fb_keeper_liquity2_eth の名前で「単位あり」と出すが、
あの単位は v2（BOLD）だけを見ている。本家 v1 の TroveManager 0xa39739ef… は bots に 1 度も出ない（notes/ledger/ethereum-0xa39739ef.md は償還だけを見て「まねない」）。
分家の thUSD・LCNY で 12-05〜06 に取れていた「清算を呼んだ人への報酬（担保の 0.5% ＋ 200 枚）」は、本家にも同じ関数・同じ形である。

## 測定（tools/rpc_quick.py ethereum、ブロック 26,705,608）
- TroveManager 0xa39739ef…：lusdToken() ＝ 0x5f98805a…、sortedTroves() ＝ 0x8fdd3fbf…、priceFeed() ＝ 0x4c517d4e…、LUSD_GAS_COMPENSATION ＝ 200、MCR ＝ 110%。
  Trove 65 個・全体の負債 23,016,149 LUSD・担保 66,885.9 ETH・全体の健全度 456.7%（係の値段 1,571.7 ドル）。安定プールの LUSD 5,852,368。
- 健全度の低い順（下から 6 個）：

| Trove | 健全度 | 負債（LUSD） | 担保（ETH） | 割れる値段 | 清算の報酬（担保の 0.5% ＋ 200 LUSD） |
|---|---|---|---|---|---|
| 0x6cc60a0b57bc882a0471980d0e2d4ad7ddf3c4bd | 166.69% | 37,716 | 40.0 | 1,037 ドル（−34%） | 0.2 ETH ＋ 200 |
| 0xe3935519abc87c090dd95ad593aa2aef10a9c409 | 203.20% | 1,841,328 | 2,380.5 | 851 ドル（−46%） | 11.9 ETH ＋ 200 |
| 0x7969a46f82bf90734d538a80cc15450d26cc871c | 244.43% | 2,713 | 4.22 | 707 ドル | 0.021 ETH ＋ 200 |
| 0xfd2a9a2c368b2e2807d6590e10b1910e08eccf50 | 255.58% | 11,069 | 18.0 | 677 ドル | 0.09 ETH ＋ 200 |
| 0x2dcd95925df5e9ed3f9080fb0d5f63a2fa55dc6c | 391.15% | 2,009 | 5.0 | 442 ドル | 0.025 ETH ＋ 200 |
| 0xdf5b9374ab6b8ff23499214be5b4f942719895e8 | 392.65% | 6,849,599 | 17,112.2 | 440 ドル | 85.6 ETH ＋ 200 |

- LUSD の売り場（Uniswap v3 の工場 0x1F98431c…F984 の getPool）：LUSD/USDC 0.05% 0x4e0924d3…（LUSD 1,045・USDC 27,089）を使う。LUSD/WETH 0.3% 0x9663f2ca… は WETH 1.24 枚だけ。
- live/Contract.sol（LiquityLiquidateKeeper）を state override で仮の番地に置き、PriceFeed の中身だけ「決めた値段を返す」に置き換えた eth_call：

| 係の値段 | 結果 |
|---|---|
| いまのまま（1,571.7 ドル） | 取り消し「TroveManager: nothing to liquidate」（正しい） |
| 1,006 ドル（仮） | 通る。WETH +0.2（0x2c68af0bb140000）・USDC +200.911610（0xbf9aafa）＝ 約 402 ドル |

- ガス：eth_estimateGas 701,231・gasPrice 約 0.076 gwei → 1 回 約 0.000053 ETH（約 0.08 ドル）。値下がりの日はガスが上がる（未確認）。

## 作ったもの
- bots/fb_keeper_lusd_eth（unit.py・manifest・live/Contract.sol・live.yaml・contracts/test/Mocks.sol）と tests/test_fb_keeper_lusd_eth.py（14 本。
  偽の TroveManager（ETH を native で払う）とプールで、WETH・USDC の額・LUSD を全部売る・owner へ全額・契約に native も残らない・割れていない Trove は断られる・
  owner 以外・なりすましの呼び返し・プールが買い切れない・WETH 不足・USDC 不足（LUSD が 0.80 ドルに下がった時）の取り消し・プールの token の順の両方を確かめた）。
- 単位は 60 秒ごと・呼び出し 2〜3 本（Trove の一覧は 10 分に 1 回）。fb_keeper_musd_mezo と同じ形（nearest・rehearsal・race_cum）。
- 共有の実行契約は使えない（報酬の ETH が native で届く）。自分の契約にした。
- 前 → 後：本家 v1 の清算の報酬を見る単位 0 → 1。試算のプラスは 0（まだ割れていない）。予行のプラスは 1 回（上の表）。

## 結論と正直な見込み
- 契約の形は本物の状態で確かめた。**取れるかは未確認で、見込みは低い**：本家の清算は昔から同じブロックの取り合いで、相手は非公開の口を使う見込み（今回は相手の受領書を読んでいない）。
  earner.md の優先順では「同じブロックで取り合う清算は後回し」だが、0e（まねた型を全部のチェーン・本家に当てる）と、表が誤って「あり」と出していた行を埋めるために作った。
- 期待値：末尾の Trove で 約 400 ドル、2 番目は 11.9 ETH（ETH 851 ドルで 約 1 万ドル）。どちらも ETH が 3〜5 割下がった日だけ。
- デプロイ代（Ethereum・約 140 万ガスの見込み・未確認）に対して、置くなら値下がりの前。審査は notes/judge/review_queue.md に 1 行。

## 次の回の最初に見るもの
成績表の fb_keeper_lusd_eth：nearest の drop_pct、rehearsal の result（sim_ok か）、errors・sec（Ethereum の paper の列は詰まりやすい）。
本家の清算の勝者の受領書（割れてからの長さ・ブロックの作り手への払い）を 3 件読む：TroveManager 0xa39739ef… の Liquidation の印を、値下がりの日（12-05）の前後で。
