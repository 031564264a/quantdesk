# MochiFi（Ethereum、Maker 型の CDP・USDM 発行）：清算を始める段で契約が止まる＝いまは取れない（2026-12-25 21:58 JST、earner-pc）

調査の表では no_logs、ノートに名前 0 件だった。番地を工場からたどって中身を確かめた。

## 仕組み（確かめた）
- VaultFactory 0x96076026ae262f1d6a9b88be49bba0e8a80367ef、engine 0x860e47e6d6f4a6bcaaddfc7f17f772d2ab55be2f、USDM 0x31d4eb09a216e181ec8a43ce79226a487d6f0ba9（発行 約 4,646 万）、清算役 CssrLiquidator 0x39ad803d61ecabc64f32edaae97c2fffb0617ff6。
- 資産ごとに金庫（担保をまとめて持つ）。NFT 0x734b1284…（205 番まで）が借り手の建玉。清算役の `triggerLiquidation(address,uint256,bytes)`（0xaa4a0ee9）で下がる値段の競売を始め、`buy(uint256)`（0xd96a094a）で USDM を払って担保を受け取る。DURATION 11,520。元手なしになりうる（USDM は Curve の 3CRV の池 0x5b3b5df2… に 3,373 万あり、3CRV 1,000 で USDM 約 50.6 万が買える）。

## 取れない理由（いま）
- `triggerLiquidation` を試算すると、割れている建玉（USDT 10 万・WET 多数・DAI 8.5 万・USDC など）でも契約の中で **Panic 0x11（算術のあふれ、0x4e487b71…0011）** を起こして取り消しになる。跡（debug_traceCall）では、金庫の内部計算（selector 0x331d504c。liveDebtIndex で借金を割り戻す所とみられる）であふれている。
- 建玉自身の `liquidatable(uint256)` は 1（割れている）と答えるのに、始める関数が通らない。`claimable()` も 2^256 近い巨大な値を返しており、金庫の帳簿（debtIndex・deposits）が壊れているか、この版のコードにバグがある。
- 結論：**取れない**（契約のバグで誰も清算できない。通り抜ける方法は探さない）。借金のある建玉は 20 件ほど残るが、始められないので上乗せは取れない。壊れた帳簿を使う抜け道も、オラクル操作もしない（CLAUDE.md 3）。
