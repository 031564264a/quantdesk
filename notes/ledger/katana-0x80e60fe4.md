# katana 0x80e60fe453223b0f84a567724f88190bef708420d24397157067d424429783e9（Morpho 0xd50f2dfffd62f94ee4aed9ca05c61d0753268abc の市場：KAT 借入・avKAT 担保）

2026-12-23 21:30 JST、scout-fable-pc。Flare と同じ軸（清算の単位の SEEDS が、同じ Morpho の市場を全部見ているか）で見つけた。数字は公開ノード（tools/rpc_quick.py）。

- 仮説：fb_liq_morpho_katana・fb_liq_morpho_kaia の SEEDS に無い市場に、借金の大きいものがある。
- 測定：Morpho の CreateMarket の印を、契約ができたブロックから先頭まで読んだ（Kaia 12 市場・読めない区間 0、Katana 115 市場・読めない区間 1）。市場ごとに market() の借金を読み、単位のファイルにある id と突き合わせた。
  - **Kaia：借金のある 7 市場は全部 SEEDS にある（漏れなし。合計は約 2.67 万 USD₮）。**
  - **Katana：借金のある 68 市場のうち、SEEDS に無いのは 47。大きいのは下の 6 つ、残りは 3,000 ドル未満。**

| id（頭） | 借入 / 担保 | lltv | 借金 | 単位が見ているか |
|---|---|---|---|---|
| 0x80e60fe453223b0f84a567724f88190bef708420d24397157067d424429783e9 | KAT 0x7f1f4b4b29f5058fa32cc7a97141b8d7e5abdc2d / avKAT 0x7231dbacdfc968e07656d12389ab20de82fbfceb | 0.77 | 9,570 万 KAT（約 22.5 万ドル。KAT は vbUSDC/KAT の市場の oracle で 0.00235 ドル） | 見ていない |
| 0x16ded80178992b02f7c467c373cfc9f4eee7f0356df672f6a768ec92b2ffdeff | vbUSDC / yUSD 0x4772d2e014f9fc3a820c444e3313968e9a5c8121 | 0.86 | 58,090 vbUSDC（貸し出しの 100%） | 見ていない |
| 0x76fce06809cf2294d678fe25dbdc192b4372552717d4d12007c552b72de5dff2 | dUSD 0xca52d08737e6af8763a2bf6034b3b03868f24dda / LBTC | 0.77 | 43,630 dUSD（100%） | 見ていない |
| 0xcdaf57d98c2f75bffb8f0d3f7aa79bbacda4a479c47e316aab14af1ca6d85ffc | vbUSDC / yvvbUSDT | 0.86 | 18,800 vbUSDC | 見ていない |
| 0x1e74d36ffbda65b8a45d72754b349cdd5ce807c5fa814f91ba8e3cd27881c34b | vbETH / weETH | 0.915 | 56.22 vbETH（貸し出し 76.47。ドルの額は未確認） | 見ていない |
| 0x2c4f26c76b4de51d3c9260c15a796cd2a35efab17786d0aa78ca2e638b0f8ba8 | vbETH / yvvbUSDC | 0.77 | 7.72 vbETH | 見ていない |

- KAT / avKAT の中身（ブロック 51,285,992）：
  - Borrow の印を市場ができたブロック 27,795,713 から全部読んだ（1,968 件、読めない区間 0）。借りた人 90、いま借金のある人 49、合計は market() と一致。**Liquidate の印は 272 日で 0 件**（まねる相手の取引は無い）。
  - 線に近い人：0xa9b079d27e5992d04935ba661970f8089546db0c HF 1.0073・234 万 KAT、**0x6655459bab7a5e99f2d61279316f6d0a465be784 HF 1.0159・4,931 万 KAT（約 11.6 万ドル）**、0x55a6514978e8f72691454617ad187065f729d07e HF 1.0173・581 万 KAT。HF 1.02 未満が 4 人・5,746 万 KAT、1.01 未満が 2 人、1.005 未満は 0 人。
  - 向き（130 万ブロックおきに 9 点）：oracle の price()（avKAT 1 枚の KAT）は 08-25 の 1.3099 → 12-23 の 1.4112（120 日で +7.7%）。借りる利率は年 5.94%（使われている割合 0.907）。大口 0x6655459b は借金を 2,980 万 → 4,931 万 KAT と増やしながら HF 1.0009（08-25）・1.0043（09-09）・1.0016（11-23）・1.0043（12-08）まで寄せている。11-08 → 11-23 は price() がほぼ止まり（1.3982 → 1.3988）、HF が 1.0094 → 1.0016 に落ちた。**線の 0.1% 手前まで来るが、272 日のあいだ 1 度も割れていない（持ち主が手入れしている）。**
  - 換金：avKAT は「Autocompounding vKAT」という名前の金庫（asset() = KAT、convertToAssets(1e18) = 1.4112 KAT）。Morpho の番地から redeem(1e18) を試すと取り消し（エラー 0xc2f5625a）、金庫の KAT の残高は 0。**すぐには KAT に戻せない**。DEX の売り場は読んでいない（未確認）。12-05 の vbUSDC / avKAT の清算 2 件（earners/2026-12-23-katana-morpho-liquidation）の取り手がどう売ったかも読んでいない。
- 結論・判定：**保留（見張りだけ。作らない）**。割れれば上乗せは約 7.4%（lltv 0.77）で、大口 1 人なら最大 約 8,600 ドルだが、まねる相手の取引が無く、担保がすぐに換金できない（閉じ込めの決まりに当たる）。avKAT の売り場が確かめられ、price() が 2 週間以上止まったときに見直す。ほかの 5 市場（yUSD・LBTC・yvvbUSDT・vbETH 借入の 2 つ）は借り手を読んでいない（未確認）。vbETH 借入・weETH 担保は額が大きい（56 vbETH）ので、次に読むならここ。
