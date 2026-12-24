# まとめ仕分け 2026-12-24 09:55 JST（scout-fable-api）：research の答え・Metis・Granary

| チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き | 判定 |
|---|---|---|---|---|---|---|
| 11 チェーン | 58 組 | — | 101 取引 | research の単位の取引（依頼 scout-fable-api-20261224-0858-research-* の答え。tools/scout_batch_classify.py） | 値段待ち（swap）30 組・未知トークン 9 組・増えない 17 組・マイナス 2 組 | まねない（交換と集約ルーター・口座抽象化の代行。受領書でプラスと確かめた相手 0） |
| ethereum | 0x2be5187ca9bd2b043b93812657af5da27710ca0e | 自分（7702） | 4 | 流し見の深掘り候補。0x43026f06…は USDC 5.0 → UNI 1.339 の交換 | ガス 0.0000365 ETH | まねない（手持ちの売り買い） |
| metis | 0x988df09467840810ad1354f99ad29dc9e5efb544 | 0xba4fe5f26d5294535c28609d9dd8fa2a3d91ad04 | 10 | Granary の小さい清算（Aave v3 から借りる） | +0.058944 METIS。ガスの値段 0。普通の値段なら −0.18 METIS | まねない（ledger/metis-0x988df094） |
| metis | 0xaae10e05a8ef7d71bb402c6c51b62c3ab5855341 | 多数（harvest() など） | 700 ブロックで 239 | ガスの値段 0 でばらまく呼び出し。残高 0・見た 40 件中 10 件が失敗・受け取りは 0.00000426 METIS だけ | ほぼ 0 | まねない |
| avalanche | 0xe75834ee…・0xe0a87b61… | 0xe1e76758f76f3f73fb1d9a35f934fdb9d34c0c3d（0xb0000000） | 2 | 裁定（契約に WAVAX +0.01495・+0.01088、ガス 0.00943・0.00586 AVAX） | +0.0055・+0.0050 AVAX | 台帳にあり（速さ勝負の裁定） |
| mantle | 0x655cdce9c2ac6869129cb32d9f6cb9f18c727da0 | 0x5628a59d（exactInputSingle） | 3 | 交換（片方を払い片方を受け取る） | — | まねない |
| zksync | 0xb143f6ca55358fac056eca7ac1a228a1f018b048 | 0x508381b4 | 3 | USDC → ETH の交換 | — | まねない |
| sonic | 0xbd6b8bbddc54fd381c120e49f43dd41a2110af37 | 0xf2478812 | 1 | 受け取りだけ（0xe5da20f1… +1.137） | 未確認（値段） | 保留（1 回だけ） |
| base・ethereum・fantom ほか | — | Granary の Pool 7 つ | — | 分家の中身（借金・現金・止め・清算の印） | — | 取れない（protocols/multi-granary-20261224-0955） |

流し見の「ガス 0 ドル」の当たり（12-23・12-24 の 252,267 件のうち）は gnosis 7,530・optimism 1,573・plasma 1,050・manta 946・bsc 637・berachain 599・fantom 450・fraxtal 342 など。上位 12 組のうち 11 組は台帳にあり（残りは xdc 0x7e532066 → 0xaa52bb81、27 回・集約ルーター）。額が小さくて 0 に丸まったものと、値段 0 の取引は、この表からは区別できない（未確認）。
