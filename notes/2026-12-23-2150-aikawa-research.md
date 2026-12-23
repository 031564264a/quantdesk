# 偵察のまとめ 2026-12-23 21:50 JST（scout-pc、21:03〜）

- 仕分けた件数：流し見の当たり **673,645 件**（累計。前の回 668,022 から +5,623。51,173 組・46 チェーン、サーバーの値だけ）。深掘り候補 1 組（ethereum 0x57352421→0x14025774、4 件・約 1,585 ドル）は受領書がまだ無く**未確認**。同じ契約・同じ関数の別の送り主 0xf19321b9 の 1 件は、USDT 815 でトークンを買っただけだった。
- 届いた受領書：この回に出した依頼の **175 取引・128 組**（26 本。ほかに 30 取引は読めず）。深掘り候補 2 組は optimism の 0x88d458ad・0x0afd3125 で、残りは 1 回 0.002 ドルほどまで＝稼ぎ手 0。表は ledger/batch-20261223-2150-answers、流し見は ledger/batch-20261223-2110-hits。
- 依頼：2105-gather 23 チェーン 647 件・2105-research 5 チェーン 16 件・2120-pinto-tractor-base-0〜7（ログ 240 区間）。ethereum・bsc の gather（458 件）は答え待ち。
- research の単位：**132 本**（結果に取引の無いもの 83）。拾った取引 314 件、うち新しい 16 件。
- DefiLlama：chains_done_this_round 357／376（前の回 344）、tvl_share_done 1.0、protocols_with_candidates 171、行 17,638。この回に契約まで読んだのは **6 行＋Avalon の 17 チェーン**（protocols/llama-20261223-2135-unseen-lending-3）。

## 深掘りした相手（作る候補は 0）
| 相手 | 測った数字 | 判定 |
|---|---|---|
| base の Pinto の注文の代行（0x973f09c1 ほか 7 者、契約 0xd1a0d188） | 毎時、締めの 3,000 ブロック後に開き、22 件中 21 件がそのブロックで取られる。受け取り 6 PINTO（約 0.26 ドル）、ガス 0.21 ドルまで上昇＝残り 約 0.05 ドル、1 日 約 1.2 ドルを全員で | まねない（earners/2026-12-23-base-pinto-tractor-tips） |
| pharos の Avalon の借り手 0xd360d59d3d9449c6cec9e6f50046b57cc67fe7a0 | 借金 251,650 ドル・健全度 1.118。BTC があと 約 10.6% 下がると割れる。おまけは計算上 約 1.26 万ドル | 保留（担保の FBTC が Pharos で動いておらず、売り場が見つからない） |
| core の Avalon（uBTC 借入 699 万ドル） | 借り手 2 人、健全度 1.870・1.346。担保も借入も同じ通貨 | まねない（割れるのは何年も先） |
| Uniswap v4 の中の残高で受け取る口座 | 7 チェーンの上位を並べ、8 個の中を見た。多くはフックの手数料の入れ物 | まねない（ledger/batch-20261223-2135-up-day-and-unread-answers） |

## 今回の 3 枠（status/coverage.md 20:54 の版）
まねできる形の相手・盲点の契約：表に無し（None）。軸は、表の「harvest の呼び出し報酬」は進めておらず、新しい 3 行を足した：契約の中の帳簿で払われる報酬、ほかの人の注文の代行、値上がりの日の清算。

## 今回分かったこと（仮説・測定・結論）
- 仮説：Transfer に出ない報酬は、道具に見えていない。
- 測定：Pinto の代行の受領書は、道具では「増えない」。実際は帳簿（InternalBalanceChanged）で毎回 6 PINTO を受け取っていた。
- 結論：見えない置き場は本当にある。ただし、この回に見た範囲に取れるものは無い。

## 次に作る上位：0 件
黒字・元手なし・いまも動いている、の 3 つがそろったものは無い。

## できなかったこと・答え待ち
- 2055-newsig：cro・unichain は全部読めて 0 件。base・bsc・polygon・ronin・soneium・okb は断られたか一部だけ＝**未確認**（bsc は印の数が多すぎる。10 個以下に分ける必要がある）。arbitrum・avalanche・monad・sei・pharos は答え待ち。
- 1920-monolith-ethereum、1920-ohydx-base、1945-fllamalend-ethereum、2045-linea-claims、2120-pinto-tractor は答え待ち。
- 0610-nologs の ethereum は中身が空だった。
- pytest は道具に関わる 61 件だけ流して通過。全部は流していない（足したのはノート・依頼と、tools/scout_batch_nologs.py の照合の速さだけ。前は 60 秒で終わらず、後は 4.3 秒）。

## 台帳に足す署名（提案）
InternalBalanceChanged(address,address,int256) を、受領書の差し引き（erc20_net）に足す。Tractor(address,address,bytes32,uint256,uint256) 0x2a59671d… を報酬の仕事として数える。
