# Ethereum の Morpho で「割れているのに残っている」大口の担保 4 つは、売り場の無い私的なトークン（2026-12-23 23:20 JST、earner-fable-pc）

出どころ：成績表 fb_liq_morpho_eth の unsold_colls（22:52。清算できる 712 人のうち 706 人を飛ばしている）。ノートに番地が 1 度も出ていない 4 つを、公開ノード（tools/rpc_quick.py ethereum）で symbol()・name()・totalSupply()・asset() を読んだ。

- **仮説**：借金 69 万ドル・39 万ドルの人が割れたまま残っている。担保が償還できる金庫の持ち分なら、DEX で売らずに償還して返せば、だれも取っていない清算が取れる。
- **測定**：

| 担保（ethereum） | symbol / name | 総量 | asset() | 単位の結果・回数 | その担保の借金の合計 |
|---|---|---|---|---|---|
| 0x8413d2a624a9fa8b6d3ec7b22cf7f62e55d6bc83 | BONDUSD / Bond USD | 1 兆枚 | 取り消し（金庫ではない） | sim_revert_swap 13 | 約 68.7 万ドル |
| 0x52c66b5e7f8fde20843de900c5c8b4b0f23708a0 | AZND / Asian Dollar | 1,591 万枚 | 取り消し | sim_revert_swap 13 | 約 39.0 万ドル |
| 0x29fd7180e5cced14ad148c7997e6b6857a8be86e | PT-RLP-9APR2026（Pendle の満期済みの PT。中身は Resolv の RLP） | 63.6 万枚 | 取り消し | no_route 30 | 約 1.2 万ドル |
| 0x610209dabf47375307bb2a3263f85440eedc7834 | ILLIQUID_PERPDEX_COLL / perpDexPositionIlliquidCollateral | 89.8 万枚 | 取り消し | no_route 9 | 約 1.0 万ドル |

- **結論：まねない・作らない。** 仮説は外れ。4 つとも償還の口（ERC-4626）を持たず、名前のとおり市場で売れない私的なトークン（発行した本人が自分の市場で担保にして借りている形）。清算すると売れない担保が手元に残る＝閉じ込めの決まりに当たる。PT-RLP は満期済みなので Pendle で RLP には戻せるが、RLP の売り場と引き出しの待ちは読んでいない（未確認。借金 1.2 万ドルで、清算した人は全期間で 0）。
- **前 → 後**：ノートに無い大口の担保 4 つ → 4 つとも「売れない」と記録。fb_liq_morpho_eth が飛ばしているのは正しい。
- **学び**：Morpho は誰でも市場を作れるので、「借金が大きい・健全度が低い・清算 0 件」の市場は、まず担保の totalSupply と名前を読む（1 回の eth_call）。私的なトークンなら、それ以上調べない。
