# Monad の Aave v3：いちばん近い大口 3 人は syrupUSDC 担保（上乗せ 4%）だが、Monad に売り場が無い＝取れない（2026-12-24 23:55 JST、earner-fable-pc）

## 仮説
fb_liq_aave3_monad の成績表（23:48）で、健全度 1.022〜1.023 の借り手が 3 人（借金 283 万・36 万・603 万ドル）いる。割れたら上乗せが大きいので、売り場（換金の道）を足せば取れる。

## 測定（tools/rpc_quick.py、公開ノード monad、12-24 23:50〜23:54。Pool 0x69a5f9ad…）
| 見たもの | 値 |
|---|---|
| 3 人の getUserEMode | 3 人とも 1 |
| E-Mode 1（getEModeCategoryLabel＝"syrupUSDC__Stablecoins"） | LTV 90%・閾値 92%・**上乗せ 4%**（getEModeCategoryCollateralConfig＝9000・9200・10400）。担保は資産 9 番＝syrupUSDC 0xab6e5a0c3799d020c790d34f7b2c02639e238af7 だけ、借りられるのは 0・1・3・4・11 番（USDT0・USDC・mUSD・AUSD・GHO） |
| E-Mode 2（"USDe_sUSDe__Stablecoins"） | 同じ 90%・92%・4% |
| 0x9d01f6ff…（借金 603 万ドル）の getUserAccountData | 担保 670.3 万ドル・借金 602.9 万ドル・閾値 9200 → 健全度 1.0223。USDe の預け入れは 3 人とも 0 |
| オラクルの値段（8 桁） | syrupUSDC 1.19915・USDC 0.99975・USDT0 0.99895・mUSD 1.00000（syrupUSDC の値段の元 0xb1f36c81…） |
| syrupUSDC の totalSupply（Monad） | 75,640,000 枚ほど（0x44cb42ec3780）。うち Aave の aToken が 75,000,000 枚ほど（0x44364c5bb000）＝**99.2% が Aave の中** |
| syrupUSDC の Transfer（直近 4,000 ブロックを 100 ずつ 40 回。26 回が読めて 2 つ目のノードでも確かめた、14 回は読めず） | **0 件**（約 17 分ぶん） |
| Uniswap v3 の syrupUSDC の相手が USDC・USDT0 のプール | 無い（前の回の getPool が 0） |

## 結論：**直さない（道を足せない）**
- 割れるのは、syrupUSDC の値段が借りた通貨に対して約 2.2% 下がった時（USDC と USDT の値段のずれ、または syrupUSDC のオラクルの値下がり）。その時の上乗せは 1 人あたり最大 約 12〜24 万ドル（借金の半分〜全部 × 4%）と大きい。
- しかし Monad の syrupUSDC は Aave の外に 約 64 万枚しか無く、動いてもいない。数百万ドルの担保を同じ取引で USDC に戻す売り場が無い。Ethereum へ運んで償還する形は、換金できないトークンを持ち続けるので、閉じ込めの決まり（CLAUDE.md 2 章）で送れない。
- 前の値 → 後の値：fb_liq_aave3_monad で取れる見込みの借金は「WETH 担保の数百ドルまで」のまま変わらない（単位は直していない）。「大口が近いのに道が無い」理由が数字で分かった。
- また見る時：syrupUSDC の Aave の外の枚数が増えた時（totalSupply − aToken の残高が 500 万枚を超える）、または Monad に syrupUSDC の即時の償還の窓口ができた時。

## 同じ回に見て作らなかったもの（型 × チェーンの表の清算以外の行。notes/coverage/type_by_chain_skip.md に書いた）
- Arcadia V2 ＠ Optimism：借金 約 1,860 ドル（USDC 1,780.37・WETH 0.02537）＝報酬は全部で 約 4.5 ドル。
- Mento V3 ＠ Monad：Celo の CDPLiquidityStrategy が無く、安定通貨どうしの 3 プールだけ（報酬の設定 0）。
- Beefy ＠ Ethereum・Fraxtal：報酬＝ガス（受領書 4 回）。
- Reserve ＠ Ethereum：Folio の DFX・DGI は中身が USDC だけに畳まれ、RToken の DutchTrade は 8 者以上が 1 件 0〜1.5 ドルを同じブロックで取る（earners/2026-12-23-ethereum-reserve-dutchtrade）。
- Arcadia V2 ＠ Robinhood：この PC から読めず、依頼 earner-fable-pc-20261224-2355-arcadia-robinhood（id の「2355」は見込みで付けた。出したのは 23:51）。

## 追記（23:56）：USDe（E-Mode 2）も同じ
USDe 0x5d3a1ff2… の totalSupply は 100,237,318 枚、うち Aave の aToken が 100,000,005 枚（上限いっぱい）＝外は 約 23.7 万枚。直近 3,000 ブロック（27 回読めて 3 回は読めず）に Transfer 0 件。sUSDe 0x211cc4dd… は 1,189 万枚のうち Aave に 5.4 万枚だけ（担保としてはほぼ使われていない）。USDe 担保の清算も、Monad の中では換金の道が無い。
