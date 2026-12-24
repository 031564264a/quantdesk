# Angle の借入（EURA の VaultManager の清算）：作らない（2026-12-25 01:20 JST、earner-fable-pc）

軸「ドルでない通貨の借入ステーブルの償還・清算」の続き。Angle は定価の窓口（Transmuter）だけ調べてあり（fb/2026-12-24-0832-none-fixed-price-windows）、借入の側（担保を入れて EURA を借りる金庫）は一度も読まれていなかった。

## 仮説
EURA の金庫の清算（VaultManager.liquidate、だれでも呼べる・割引は健全度が下がるほど増えて上限 4〜13%）は、Angle が縮んだ後は見ている人が少なく、「競争の無い古い場所」になっている。

## 測定（公開ノード、tools/rpc_quick.py。01:10〜01:20）
読み方：EURA の treasury() → vaultManagerList(i) → 各金庫の collateral()・totalNormalizedDebt()×interestAccumulator()・vaultData(i)・oracle().read()。

| チェーン | treasury | 金庫の数 | 借金の合計（EURA） | いちばん大きい金庫 |
|---|---|---|---|---|
| Ethereum | 0x8667dbebf68b0bfa6db54f550f41be16c4067d60 | 14 | 約 54,380 | WBTC 0x241d7598bd1eb819c0e9ded456acb24aca623679：54,274（借り手 3 人） |
| Arbitrum | 0x0d710512e100c171139d2cf5708f22c680eccf52 | 5 | 約 12,270 | WBTC 0xf664118e79c0b34f1ed20e6606a0068d213839b9：11,013 |
| Polygon | 0x2f2e0ba9746aae15888cf234c4eb5b301710927e | 6 | 約 2,390 | WBTC 0x0945de4f…：1,308、USDC 0xfb16d8e9…：1,082 |
| Optimism | 0xe9f183fc656656f1f17af1f2b0df79b8ff9ad8ed | 3 | 約 62 | — |
| Avalanche | 0xa014a485d64efb236423004ab1a99c0aaa97a549 | 2 | 5 未満 | — |
| Gnosis | 0x5addc89785d75c86ab939e9e15bfbbb7fc086a87 | 0 | 0 | — |
| USDA（Ethereum・Arbitrum・Base） | 0xf8588520…・0x79e4df07…・0xdd6a0a00… | 1・0・0 | 0 | — |

全チェーンの合計は 約 6.9 万 EURA。どの金庫も paused＝0・名簿（whitelistingActivated）＝0 で、清算そのものは開いている。

借り手ごとの健全度（担保 × 契約の値段 × 担保の係数 0.725 ÷ 借金。1 を割ると清算できる）：
| チェーン | 金庫の番号 | 担保 | 借金（EURA） | 健全度 | 割れるまでの BTC の値下がり |
|---|---|---|---|---|---|
| Arbitrum | 23 | 0.3037 WBTC | 8,640 | 1.183 | 約 15.5% |
| Ethereum | 11 | 2.0000 WBTC | 37,266 | 1.799 | 約 44% |
| Ethereum | 32 | 0.9146 WBTC | 16,437 | 1.865 | 約 46% |
| Ethereum | 21 | 0.0347 WBTC | 571 | 2.035 | 約 51% |

返す EURA の買い場（Arbitrum）：EURA の総発行量は 約 72,500 枚。Uniswap v3 の EURA と USDC・USDC.e・WETH・USDT・WBTC の 17 プールは、EURA の残高が合計 5 枚未満（いちばん多い WETH の 0.01% のプールで 2.4 枚）。

## 結論
**作らない。**
- いちばん近い Arbitrum の 1 人（8,640 EURA）は、返す EURA を同じ取引の中で買う場所が無い（Uniswap v3 に 5 枚未満）。EURA を前もって持つ形になり、「元手が要らない」のふるいで落ちる。Ethereum から橋で運ぶのは 1 取引で閉じない。
- Ethereum は、EURA を定価の窓口（EURC → EURA、手数料 0）で作れるので元手なしで閉じられるが、借り手 3 人とも BTC が 44% 以上下がらないと割れない。借金の合計も 5.4 万 EURA（割引の上限 7.5% で、全部取れても 約 4,000 ユーロ）。
- Polygon・Optimism・Avalanche は借金が合計 2,500 EURA 未満。

## 残り
- 過去にだれが清算したか（12-04〜12-06 UTC の LiquidatedVaults、4 チェーン）は依頼 earner-fable-pc-20261225-0118-angle-liq-<chain> の答え待ち。清算者が居れば、その人が EURA をどこで手に入れたかを 1 件読む（Arbitrum の買い場が Uniswap v3 以外にあれば、上の結論を見直す）。
- 見直す時：Ethereum の金庫 11・32 の健全度が 1.2 を切ったら（BTC が 約 33% 下がったら）、共有の実行契約で組める（Uniswap v3 で USDC を借りる → EURC → 窓口で EURA → liquidate → WBTC を売る）。
