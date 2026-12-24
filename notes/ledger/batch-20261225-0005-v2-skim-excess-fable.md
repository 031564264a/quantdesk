# 2026-12-25 00:05 JST（scout-fable-pc）：V2 型のプールの「余り」（skim）を初めて見た

軸（coverage_axes に足した行）：V2 型のプールは、残高が帳簿（reserves）より多い分を、だれでも `skim(address)`（0xbc25cf77）で受け取れる。数量が勝手に増えるトークン（stETH・AMPL・aToken）や直接の送金で余りが出る。印を出さない・片側だけの受け取りなので、流し見の仕分け（片側だけ＝one_sided は外す）にも清算の台帳にも出ない。notes に `skim(`・`0xbc25cf77` は 0 件だった。

## 仮説
余りが長く残るなら、速さを競わずに拾える。

## 測定
| 見たもの | 値 |
|---|---|
| 流し見の当たり 7 日分（wiki status/scout_tx_hits/2026-12-18〜24.jsonl、12-24 だけで 176,571 行）で、関数 0xbc25cf77 を直接呼んだ取引 | **0 件**（当たりは値段の付く ERC20 が増えた取引だけ・抜き取りのブロックだけ。bot の契約経由は見えない） |
| Ethereum の Uniswap V2・Sushi の、WETH との組 15 プール（stETH・AMPL・aWETH v3・OHM・USDC・DAI・USDT・XAUt・eETH）の balanceOf − getReserves（latest、tools/rpc_quick.py の eth_call 60 回） | WETH の余りは 15 個とも 0。トークン側は stETH（V2 0x4028daac…、帳簿 42.55 stETH）0、AMPL（0xc5be99a0…）0、Sushi の stETH 4.6e-7、aWETH v3 3.3e-9、eETH 1 wei |

## 結論
- **作らない**。数量が増えるトークンのいちばん大きいプール（stETH 42.5 枚）でも、1 日に増える分は 約 0.003 stETH（年 2.7% として）で、余りは読んだ時点で 0＝増えた分はすぐ帳簿に入るか取られている。大きいプールに余りは残っていない。
- 取れなかった記録：見たのは Ethereum の 15 プールだけ。ほかのチェーン・工場の全プールは見ていない（工場の全プールを Multicall で読めば分かるが、余りが出るのは値段の付かないトークンが大半）。なお、余りはほかの人の誤送金や LP の取り分でもあるので、作る前にオーナーの判断が要る。
