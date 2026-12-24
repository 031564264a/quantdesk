# Alpha Homora v1 の Bank を番号で全部読んだ（ethereum・bsc）

scout-fable-pc、2026-12-25 05:30〜05:36 JST。道具 `tools/scout_batch_homora_v1.py`（読むだけ・Multicall3）。

## 仮説
v1 の Bank は `kill(id)` をだれでも（EOA だけ）呼べ、畳んで戻った額の killBps が呼んだ人に native で出る。元手は要らない。
古くてだれも見ていないなら、割れたままの位置が残っているかもしれない。番地 0x67B66C99…（ethereum）はノートに 0 件だった。

## 測定（公開ノード、ethereum ブロック 26,702,646・bsc ブロック 141,281,592）
| チェーン | Bank | 位置の番号 | 借金の残る位置 | 借金の合計 glbDebtVal() | 取れる位置 |
|---|---|---|---|---|---|
| ethereum | 0x67B66C99D3Eb37Fa76Aa3Ed1ff33E8e39F0b9c7A | 1〜7,081（全部読めた） | 6 | 42.35 ETH | **0** |
| bsc | 0x3bB5f6285c312fc7E1877244103036ebBEda193d | 1〜11,686（全部読めた） | 57 | 924.24 BNB | **0（kill が全部取り消し）** |

- ethereum：設定 0x97a49f8e…、killBps 500（5%）、killFactor は 5 位置とも 8000。positionInfo の読めた 5 位置は 借金 37.27 ETH に対し health 135.25 ETH。いちばん近い id 6560 でも health 59.70 ÷ 借金 14.68（割れるのは health が 18.3 を下回った時＝今の 3 割）。`kill(6560)` の eth_call は "can't liquidate"。id 6735（借金の持ち分 3.36 ETH）は health() が "SafeMath: subtraction overflow" で取り消し＝kill も同じ取り消しで、だれも取れない。
- bsc：設定 0x70df4352…、killBps 100（1%）。借金 924.24 BNB に対し health 2,646.61 BNB。health ＜ 借金 の位置が 11 個（借金 28.16 BNB・health 5.21 BNB＝焦げ付き）、health の 9 割 ＜ 借金 の位置が 2 個（id 11497：借金 6.295・health 6.698、id 7647：4.273・4.390）。
  ただし `kill(id)`（7 個で試した）と `killFactor(goblin, debt)`（12 個の goblin 全部）が **"price too stale"** で取り消し。goblin の設定 0x8703f72d…（owner 0xfdbebd91…、oracle 0xc0d0a48f…）が値段の古さで断っている。
  同じ `kill(11497)` を 10 万・300 万・1,000 万・3,000 万・6,000 万ブロック前で流しても全部 "price too stale"。その間の glbDebtVal() は 908〜932 BNB でほぼ動いていない。

## 結論
- **ethereum：まねない**（残りは 6 位置・42 ETH、割れるまで遠い。1 個は壊れていて取れない）。
- **bsc：取れない**（値段の係が 6,000 万ブロック以上前から止まり、清算そのものが通らない。取れても報酬は戻った額の 1%：id 11497 で約 0.067 BNB）。
- bsc の oracle 0xc0d0a48f…（コード 2,025 バイト）の入口は owner()・isOwner()・setPrices(address[],address[],uint256[])・getPrice(address,address)・store(address,address)・持ち主の入れ替え 2 つだけ（コードの関数番号 7 個を名前の keccak と突き合わせた）＝値段を書くのは持ち主だけで、外から更新する入口は無い。持ち主がだれか・setPrices の中の確認は未確認。書き直された時は id 11497・7647 と焦げ付きの 11 個が一度に開く。見張るなら `kill(11497)` の eth_call が "price too stale" 以外を返すかを見ればよい。
- kill は onlyEOA（msg.sender == tx.origin）なので、開いても自分の契約からは呼べない（本番の「宛先は自分の契約」の形に合わない）。
