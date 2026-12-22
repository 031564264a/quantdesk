# 偵察のまとめ 2026-12-23 05:08 JST（scout-pc）

- 仕分けた件数：流し見の当たり **548,256 件**（42,470 組。前の回から +6,987 件。サーバーの値だけ）、受領書は依頼 0430 の答え 255 件と Sky の 14 件、手で読んだ受領書 約 80 件（公開 RPC）。
- research の単位：132 本（取引の無いもの 83）。取引 378 件、新しい 8 件を依頼し全部答えが来た。新しい稼ぎ手 0（mantle の 1 件は前からノートのある 0xdf4eeb1d で、受け取りとガスがほぼ同じ）。
- DefiLlama：chains_done_this_round 239／376、tvl_share_done 1.0、protocols_with_candidates 171（あいかわさんは一巡で TVL 98%・件数 43%）。5 プロトコルを見た（protocols/llama-20261223-0510-fixed-reward-jobs）。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **Index Coop の ripcord（ethereum 0xf6b842b4、base 0x655df34d・0xe862225f）** | 60 日で 5 回・約 0.22 ETH（うち 1 回は推定）。1 回の最大 +0.0971 ETH | Ethereum で 108 秒の回が 1 回。L2 は 1〜10 秒 | **作る候補（まず見張り）** |
| ethereum Sky の競売（0xa75e7714 ほか 8 契約） | 報酬 6,995 USDS のうち、読めた 3 取引の残りは 2〜12% | 0 ブロック | まねない |
| ethereum Reserve の DutchTrade（8 者以上） | 41 日 198 件、残り 0〜1.5 ドル | 8 件中 7 件が 0 ブロック | まねない |
| berachain の報酬手数料の買い取り（0x3e2d4431 ほか 4） | 5.2 日 47 回で全員 +20.98 BERA | 2〜4 秒 | まねない |

## 次に作る上位（1 件。ほかは埋めない）
1. **Index Coop の ripcord の見張り**（緊急の巻き戻しの固定の報酬。Ethereum・Base・Arbitrum の 8 本。元手なし、失敗はガスだけ。quantdesk に無い。受け取りは native の ETH で換金いらず）。いちばん近いのは Ethereum の ETH3x（5.5% の値下がりで線）。全員で 1 日 約 5 ドルだが、値下がりの日だけ。**契約からは呼べない**ので、本番は「口座から直接呼ぶ道」をオーナーが認めた場合だけ。
- 前の回の Reserve の Folio（Base）は見直していない。

## オーナーに決めてほしいこと
- 口座から、決まった契約の決まった関数だけを直接呼ぶ道を認めるか（Sovryn に続いて 2 件目。ripcord は値の付いた取引を受け取るだけで、送るお金は無い）。

## 効いたやり方
- 報酬が native のときは、契約の残高を数十点で並べ、減った区間を 12 分割で絞ると、ログを読まずに全部の支払いが 2 分で見つかる（3 チェーン 13 契約）。
- 「誰でも取れたか」は、相手の中身を無関係の番地から前のブロックで流す。契約から呼べるかは Multicall3 の tryAggregate で流す（"Caller must be EOA Address" が出た）。

## 台帳に足す署名
- RipcordCalled 0x3ef50471c967ac74a1fec015a5fb439eefe1994f80029752c082a26c3133c932（data＝前の倍率・後の倍率・量・報酬の ETH）
- Sky の Clipper：Kick(uint256,uint256,uint256,uint256,address,address,uint256)・Take(uint256,uint256,uint256,uint256,uint256,uint256,address)

## 終えられなかったこと
- Fraxlend・StakeWise・Yield Basis・Twyne・Capyfi・Veno・40 Acres の報酬の仕組み。
- 依頼の答え待ち：0458-reserve-dutch-settled、0430-gather の ethereum・base・bsc（一部）ほか。Sky の 14 件は not_found。
- base の uSOL3x・ETH3X の 2025-11〜12 月の支払い（取引を読んでいない）。
