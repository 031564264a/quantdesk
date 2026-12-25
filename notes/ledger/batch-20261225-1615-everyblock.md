# 毎ブロックの先頭に同じ宛先が並ぶもの（2026-12-25 16:08〜16:15 JST、scout-pc）

道具：tools/scout_batch_everyblock.py（公開 RPC。1 チェーン 20 ブロック）。27 チェーンのうち読めたのは 26（moonbeam は読めない）、520 ブロック。

**仮説**：1 ブロックごとに枠が戻る仕組みは、発行と売りが別の取引だと台帳にも流し見の候補にも出ないが、ブロックの先頭には必ず並ぶ。
**測定**：pls は 1 位と 2 位が写しの Lido の発行（20 ブロック中 16 と 13）で、仮説どおり出た。ほかの 25 チェーンでは、ノートに無い宛先の受領書を 21 件読んで（下の表）、まねる相手 0。
**結論**：道具は効くが、静かな 20 ブロックでは PulseChain のほかに同じ形は見えない。

| チェーン | 宛先（頭 8 桁） | 受領書 1 件の中身 | 判定 |
|---|---|---|---|
| ethereum | 0xd37bbe57・0x3f3ee0a9・0x8d02bb7f | USDT 1,185.84 を送り出す・native 1.122 の送金・自分への取引（ログ 0） | 送金の係 |
| berachain | 0xd2f19a79（毎ブロック） | 送り主 0xffffffff・ガス 0。チェーン自身が流す報酬の配り | 外の人の出番なし |
| berachain | 0x3567afda | 送り主が HONEY とみられる 0xfcbd14dc を 0.0000976 枚受け取る（送り主 3） | 小さい |
| berachain | 0x3594fcaa・0x9e5e7746 | ログ 0 | 書き込みだけ |
| optimism | 0x0dee2edb・0x7ca0b75e・0xfb4e4811 | 口座の増減なし | 書き込み・係 |
| unichain | 0x6877a721 | ログ 0 | 空振りか書き込み（未確認） |
| core | 0x5c57eea4・0xaca4c9c3・0x428a755a | 取り消し・3,583 単位の受け取り・93 単位の受け取り | 小さい |
| kaia | 0xcb56b163・0xf93b0d3e | 口座の増減なし（ログ 50・1） | 値段の書き込みとみられる（未確認） |
| gnosis・rsk・hyperevm・arbitrum・ink・celo・polygon | 0x37de961d・0xafb1b8c3・0x233ff29b・0xe5af4835・0xd32b7a6a・0xff80f069・0x0ad5b1d0・0xa5e1a817・0xe3333700・0xad000f8f | 送り主の ERC20 の増えなし | 係・送金 |

native の受け取りは受領書に出ないので、ログ 0 のものは「増えていない」とまでは言えない。1 件ずつしか読んでいない。

## 同じ回の research の取引
132 本（結果に取引なし 80 本）・取引 331 件、うち新しい 15 件（ethereum、ds_scout_bundler_profit・ds_scout_cow_settlement）の受領書を公開 RPC で読んだ。CoW の決済 6 件（決済の契約に残るのは最大 0.00027 WETH）と口座抽象の束ね役で、片側の増え・まねる相手 0。

## 台帳の新しい行（tools/scout_batch_unseen.py：番地がノートに無いもの 3 行＋借り手 1）
| チェーン | 番地 | 中身 | 判定 |
|---|---|---|---|
| pls | 0x3a452f057b78b1f27c11fd63ce2577040b789bf2 | Compound v2 の写しの清算（131 取引） | earners/2026-12-25-pls-compound2-cdai-liquidation |
| berachain | 0x4eb3351066494852a03ffbbde40a9776380ce20d | Euler の清算 1 件（0x4a7b3673d05b747b94a6e5ac64085bc725c4b06d4b9abf514add69f42c7b300e、取り手は台帳にある 0xfe759a8f）。残り 0.0000441 枚とガス 0.00167 BERA | 小さい |
| ethereum | 0x4c2401b490cec2ac30f54c9c4f3c65c2677ae07f | Morpho の清算 1 件（0xce0b05a890f2fa2edd6d4e1ce5df6df395d4866312e500152d3b05ae32ae2602）。+0.0000158 WETH、ガス 0.0000151 ETH | 残り 0 |
| ethereum | 0xf4fe844839c1cbc17dc9ec52e12a8448b354c6ff | Beefy の harvest 1 件 | 読んでいない（harvest は閉じた型） |
