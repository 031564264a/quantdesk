# 偵察のまとめ 2026-12-23 21:05 JST（scout-pc）

- 仕分けた件数：流し見の当たり **668,022 件**（累計。Fable 側の 19:45 の 660,067 から +7,955。50,784 組・46 チェーン、サーバーの値だけ）。深掘り候補は 8 組で、うち polygon 0xed2d5f94・bsc 0x783d7044・0x2ded6f76 は受領書で自分のお金の交換と確かめた。ethereum の 0xa62dc925・0xceee0779・0x8f39c770 は届いた 1 件ずつがどれも両側の売買。0x8da35479（流し見で 7 件・約 1,158 ドル、Safe の execTransaction）と 0x19ed284c は受領書が無く未確認。
- 届いた受領書：**371 件**（19 時台の依頼 169 件・118 組、20 時台の依頼 202 件・146 組。Fable 側の依頼の答えを含む）。深掘り候補は ethereum 0x7e79a817→0x1fd3a401 の 1 組で、6 回で +0.0028 WETH・ガス 0.00275 ETH＝残り 0（Beefy の harvest）。表は ledger/batch-20261223-2100-{hits,answers19,answers20}。
- 依頼：2030-gather 718 件・2030-research 9 件（ethereum・bsc の gather は答え待ち）、2045-linea-claims 274 件、2055-newsig 13 チェーン 360 件。
- research の単位：**132 本**（結果に取引の無いもの 84）。拾った取引 313 件、うち新しい 9 件。
- DefiLlama：chains_done_this_round 344／376、tvl_share_done 1.0、protocols_with_candidates 171、行 17,599。この回に契約まで読んだ行は **8**（protocols/llama-20261223-2100-unseen-names）。候補の無い理由は no_logs 3,565・no_candidate 473 ほか。

## 深掘りした相手（作る候補は 0）
| 相手 | 測った数字 | 判定 |
|---|---|---|
| linea の Davos の競売（買い手 0x4d396974c5813159c704e96acdada21eb01005ed、0x659d671e3a2a529874af32e507f91232bad4cd273d8c2513fe399a6defa77055 ほか 3 件） | 1 件の競売で +36.3 USDC、ガス 0.000262 ETH、払った DUSD は 41 枚（市場で約 1.4 ドル）。5,379 ブロックの間に 4 回とも黒字 | まねない（いま借金 0。1 度きり） |
| Taiko の橋の伝言の配達（ethereum 0xd60247c6848b7ca29eddf63aa924e53db6ddd8ec） | 残高の差で 1 取引 +0.000003〜+0.0000275 ETH（9 件） | まねない（証明が出た次のブロックで取り合い、数セント） |
| Linea の橋の伝言の配達（linea 0x508ca82df566dcd1b0de8296e70a96332cd644ec） | 55 件のうち手数料つきは 1 件（0.0005 ETH） | まねない（係が 1 ブロックで届ける） |
| ethereum 0xa9ddc8833a7eecbcfd48f6cba17c521099683615 の清算 | 送り主の残高は 3 件とも −0.0085〜−0.0205 ETH | まねない（赤字） |

## 今回の 3 枠（status/coverage.md 20:03 の版）
まねできる形の相手・盲点の契約：表に無し（None）。軸「溜まった報酬の分配・harvest の呼び出し報酬」：ノートに番地の無い harvest 88 行のうち、受領書が届いた ethereum の 6 件は残り 0。残りは未確認。新しく見たのは「橋の伝言の配達」と「Maker 型の競売の印」。

## 次に作る上位：0 件
この回に、黒字・元手なし・いまも動いている、の 3 つがそろったものは無い。

## できなかったこと・答え待ち
- 新しい印 37 個は、arbitrum・base・bsc・polygon・unichain・soneium・ronin・okb・pharos・cro・sei・avalanche・monad が未確認（依頼 2055-newsig-*）。bsc の USDD（1,900 万ドル）もここに入る。arc・etlk・rsk・somnia・eni・plume は断られたか一部だけで、依頼も出していない。
- Davos の arbitrum・optimism・mode の借金、ethereum の sfrxETH・wstETH の担保の量。
- 前の回からの答え待ち：1920-monolith-ethereum、1920-ohydx-base、1840-trove1-*（届いた 29 本で当たりは astr の 1 件だけ。polygon・ronin・monad・rsk は中身がエラー）。
- pytest は流していない（足したのはノートと依頼だけ）。

## 台帳に足す署名（提案）
Maker 型の Kick 0x7c5bfdc0a5e8192f6cd4972f382cec69116862fb62e6abff8003874c58e064b8、Take 0x05e309fd6ce72f2ab888a20056bb4210df08daed86f21f95053deb19964d86b1（vat() が Sky でないものだけ）。
