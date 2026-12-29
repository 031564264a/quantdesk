# 担当 C の結果（2026-12-30 02:15 JST。読み取りだけ）

> 2026-12-30 の調査（依頼：清算の制限の解除／割引の預かり証）。調査役が公開の RPC で読んだ結果をそのまま載せる。**数字は調査役の読み取りで、別の目での確かめ直しはしていない。** まとめは README.md。

## 1. 見た数
- markets.json は 233 行（in.json 210 のうち試験網 32 は外し、大きい所を 55 足した）。止まっている・許可制 77、できる 1（Dolomite Arbitrum）、未確認 155（ほとんどが借金 0 か種類不明で、今回は読み直していない）。
- Silo の許可の付け外し（XDC と同じ仕組み）は、ほかのチェーンにもある（工場は 13 チェーン）。
- XDC の 12-18 の解除の中身は、名簿の入れ替えではなく、同じ取引の PLC 6 個の `setEnabled(false)`。既存ノートの説明は直す必要がある。

## 2. いま解けたら残る額
| 市場 | 借金 | 割れ | 残る額 | 解除の条件・予定 |
|---|---|---|---|---|
| Sky LSEV2-SKY-A（Ethereum、clip 0x836f56750517b1528b5078cba4ac4b94fbe4a399） | 7,906 万 USDS・26 金庫 | 6 金庫・2,406,658 USDS | 条件つきで約 +185,000 ドル（競争なしの上限） | Sky の投票で stopped を 3→0。予定なし |
| Silo 181（Ethereum、siUSD） | 16,053 USDC | 0（健全度 1.0069） | いま 0。割れた後なら最大 約 565 ドル | Safe 3/4。予定なし |
| Silo 20（Sonic） | 約 7,070 ドル | 端数だけ | 0 | 同じ型の Safe。名簿の人が取り切っている |
| Euler 0x7fab04ff2717d9a6b71a51c56c29697179597d40（Ethereum、ynRWAx 担保） | 1,198,779 USDC | 19 人・727,589 USDC | 出せない（帳簿 +31,600 ドル。ynRWAx を売る所も即時の引き出しも無い） | Safe 3/5。予定なし |
| Euler 0x39de0f00189306062d79edec6dca5bb6bfd108f9（Avalanche） | 7,816,477 USDC | 4,737 USDC | 出せない（担保 WETH.e の金庫が引き出し停止） | Safe 2/6。予定なし。次は 217 万 USDC が健全度 1.023 |
| Euler 0xd001f0a15d272542687b2677ba627f48a4333b5d（Ethereum、USD0） | 4,043,435 USD0 | 0（最小 1.1213） | 0 | hook の許可制。Safe 6/11 |

Sky の計算の前提：値段の上限 0.025 ドルのまま stopped だけ 0 になること。競りの始値 0.03 で買い、市場 0.0437 の売り場で売る。上限が 0.0312 以上（清算率を 145% に戻すなら 0.0377 以上）に上がると割れは 0 になり、この機会は消える。stopped を 0 と置いた試しで、関係ない番地の bark は 4 金庫で通った。take と売りまで通した試算はしていない。

## 3. 過去の解除（90 日・30 日とも同じ）
- XDC の見本を除いて 5 回：Silo 4 回（Arbitrum・Avalanche・Sonic 12-18、Ethereum 12-19。同じ一斉の作業）、Euler 1 回（Ethereum 0x63ba834bff27dd1d80533a56ca27aa058aaa1130、12-05 11:37）。
- Silo 4 回の後の清算は 0 件。Euler は開いた時点の割れが 約 5.5 USDC で、ガス代 約 6 ドルに届かない。
- 自分が先に取れた額：読めた範囲で 0 ドル（最大の日を除いても 0）。見本の XDC は +216.01 USDC・5 時間 48 分。

## 4. 見張り
- data は markets.json の watch_calls。Multicall3 で 1 チェーン 1 本。XDC だけ 1 件ずつ（2 本）。
- Ethereum を 12 秒、Avalanche・Sonic・XDC を 60 秒、BNB・Base・Plasma・Berachain を 300 秒なら、1 日 約 14,100 本。
- Sky は stopped のほかに cap（値段の上限）と hat（選ばれた spell）を見る。MCD_PAUSE 経由なら 48 時間前に分かる。

## 5. いまある bot
- Silo 20（Sonic）は fb_liq_silo2_sonic が入っている。開けばそのまま動く見込み（コードを読んだだけ）。
- Silo 181・142 と Euler の ynRWAx を見る bot は無い。どれも額が小さいか換金できないので、足さない。
- 足すなら Sky LSEV2-SKY-A の 1 本だけ。S/dash/bots に無い。型は fb_govexec_comp2_eth（決定の実行 → 清算）、まねる相手は notes/earners/2026-12-23-ethereum-sky-clipper-kick-take.md。先に take までの試算が要る。

## 6. 分からなかったこと
- Sky：清算の再開と上限の引き上げのどちらが先か。CLIPPER_MOM で待ちなしに開けるか。競争の強さ。
- Silo 142（Avalanche、43,229 USDC）の借り手ごとの健全度。XDC 3007 は値段の元が答えない。Silo の解除の時点の割れ。
- Lista 171 市場の借り手と割れ（全部閉じたまま。90 日で開いた市場 0）。
- Morpho の写し 6 か所（Polygon・Flow・Morph・Eden・Ethpar・Elysium）は、公開の口が狭いか無く、市場の番号を読めない。
- Euler は 10 日おきの標本なので、間で閉じて開いたものは見えない。HyperEVM・BNB・Polygon・TAC の履歴は未読。
- Fraxlend・Gearbox・GMX・Dolomite・Sovryn・Fluid・Liquity 型・LlamaLend の履歴、Fluid と Liquity 型のいまの停止は未読。
