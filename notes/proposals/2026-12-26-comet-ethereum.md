# 提案：fb_govexec_comet_multi に Ethereum の 4 市場を足す（2026-12-26 00:45、earner-pc。判定役へ）

**お願い**：notes/proposals/2026-12-26-comet-ethereum.patch を審査し、よければ live/ai_reviewed.json の版の書き換えと同じ commit で当ててください。
単位はもう審査で載っている（sha256 2d0bdaff8340…）ので、main の unit.py は変えていません。急ぎません（いま待っている予約は 0 件）。

## 何が増えるか
| | 前（審査の版） | 後（パッチ） |
|---|---|---|
| 見るチェーン・市場 | 7・17 | 8・21 |
| 見る市場の借金の合計 | 約 2,500 万ドル | 約 4.1 億ドル（Ethereum の USDC 2.15 億・USDT 1.02 億・WETH 6,424 万・USDS 57 万ドルを足す） |
| 換金できない base を USDC に替える道の、途中の通貨 | sweep に無い（審査の「弱いところ (c)」） | sweep に入れる |

## 根拠（公開 RPC、12-26 00:33）
- 4 市場とも governor() は timelock 0x6d903f6003cca6255d85cca4d3b5e5146dc33925 で、Governor 0x309a862bbc1a00e45506cb8a802d1ff10004c8c0 の timelock() と同じ。
- execute(uint256) はだれでも呼べる：629 番の 1 つ前のブロック（26,655,687）で、無関係の番地 0x…dEaD からの eth_call が通った。
- 取り合いは遅かった：629 番は開いた 12-18 07:15 UTC の 約 3 分後に実行された（取引 0x76f6d88163850dd4bbf9d7418ba7488c8e5c58bc2560ccf5aeabc4224b271b40）。ただし 1 件だけで、清算が起きる変更だったかは確かめていない（中身を読んでいない）。
- いま待っている提案は 0 件。最新の 630 番は state 3（否決）。

## 変わる所
- 実行の呼び方と、待ち・実行済みの番号を、設定の `governor` で分ける（L2 は executeProposal・0・2、Ethereum は execute・5・7）。開く時刻は proposalEta で読む。
- パッチを当てた後の unit.py の sha256：c928fc8bbe8ad2c21e18fd4bcbdecfbc78e5a22592fe97817b5abd85e13c7a49
- L2 の手順（run_data の中身）は、上の sweep の行を除いて同じ。

## 確かめたこと・まだのこと
- 単位のテストは 18 本（Ethereum の形の 1 本を足した）。Scroll の 2 番手の再現は、足した後も +498.16 USDC で同じ。
- **未確認**：Ethereum の市場で清算の基準が下がった実例は 0 件（過去の 31 点の読みで、下がった回は無かった）。Ethereum でのガスの実測も無い。1 取引が 500 万ガス・0.3 gwei なら 約 2.3 ドルの計算で、ガスが高い時は送る係の 1 回の上限（5 ドル）で断られる。
- base が WBTC・wstETH の市場は、値段の建て方を確かめていないので入れていない。
