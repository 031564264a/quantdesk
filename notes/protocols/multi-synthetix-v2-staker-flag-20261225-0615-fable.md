# Synthetix v2 の staker の flag／liquidate の報酬（optimism・ethereum）

2026-12-25 06:12〜06:13 JST、scout-fable-pc。名前の突き合わせで notes に 0 件だった入口（flagAccountForLiquidation）。割れた staker に印を付ける人・畳む人に SNX の定額の報酬が出る（元手なし。印 → 待ち時間 → 畳む の 2 取引）。

| チェーン | Liquidator（AddressResolver.getAddress("Liquidator") で読んだ） | flagReward | liquidateReward | liquidationRatio | 待ち時間 | 直近の印 |
|---|---|---|---|---|---|---|
| optimism | 0xb589af3f2e3377a9a57da74be1b6598926479505（resolver 0x1Cb059b7…） | 1 SNX | 2 SNX | 0.625 | 28,800 秒 | 読めた 18 区間（18 万ブロック＝約 4.2 日）で **0 件**（32 区間は時間切れで未確認） |
| ethereum | 0x8e9757479d5ad4e7f9d951b60d39f5220b893d6c（resolver 0x4E3b31eB…） | 10 SNX | 20 SNX | 0.625 | 28,800 秒 | 読めた 16 区間（16,000 ブロック＝約 2.2 日）で **0 件**（34 区間は未確認） |

- 値段（測った）：optimism の ExchangeRates 0x913bd76f….rateForCurrency("SNX")＝**0.1157 ドル**（invalid＝false）。報酬は optimism で 1 人あたり 3 SNX＝約 0.35 ドル、ethereum で 30 SNX＝約 3.5 ドル（2 取引のガスと 8 時間の待ち）。
- optimism の借金の持ち分（SynthetixDebtShare 0x45c55bf4….totalSupply）＝1,058 万。staker は残っているが、だれが割れているかは持ち分の印を読まないと並べられない（読んでいない＝未確認）。
- ethereum の ExchangeRates・Issuer・DebtShare の読みは取り消し（resolver から引いた番地。置き換え中か、読み方の誤りかは未確認）。
- 判定：**まねない**（報酬が定額の SNX で、1 人 0.35〜3.5 ドル。14 日に 50 ドルには 15 人以上の割れが要るが、読めた範囲で印 0 件）。30 日分の印は依頼 scoutf-20261225-0633-snx-liquidator-optimism・-ethereum の答え待ち（id の「0633」は時刻の見込み違い。出したのは 06:12）。

## 追記（06:24、依頼の答え）
- scoutf-20261225-0633-snx-liquidator-optimism：130 区間（1,300,000 ブロック＝約 30 日）全部読めて印 **0 件**。-ethereum：44 区間（220,000 ブロック＝約 30 日）全部読めて印 **0 件**。flag も取り消しも 30 日に 1 回も無い＝**まねない**で確定（空を返す提供元の疑いは、公開ノードで読めた直近の区間も 0 件だったことで弱い。別の提供元では確かめていない）。
