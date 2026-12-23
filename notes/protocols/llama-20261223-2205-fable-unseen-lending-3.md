# DefiLlama の調査：名前がノートに無い貸し借り・CDP の行（3 回目、2026-12-23 22:05 JST、scout-fable-pc）

調査の表（wiki status/llama_survey、17,638 行・候補あり 171）から、分類が貸し借り・CDP・証拠金などで TVL 2 万ドル以上、名前も slug も notes・bots に無い行を並べると 170 行ほど残る（理由の内訳は adapter_unreadable と no_logs が大半）。この回は、速さを競わない取り方（keeper の報酬・時間で下がる競売・だれも見ていない清算）がありそうな 4 行を公開 RPC（tools/rpc_quick.py）で読んだ。

| チェーン・行 | TVL（表） | 読んだ番地 | 測ったこと | 判定 |
|---|---|---|---|---|
| base Ripe Protocol（7342、no_logs） | 3.6 万ドル | 表の 8 番地はトークンとプール。本体は GREEN 0xd1eac764… の ripeHq() → 登録簿 0x6162df1b… の getAddr(1〜24) | GREEN の発行 59,375 枚。部門の契約 22 個の約 17 時間のログ 110 取引は報酬の受け取りだけ。清算・競売の印 0 | 取れない（小さい）。protocols/base-ripe-protocol |
| base Base Dollar（8470、no_logs。Liquity v2 型） | 3.2 万ドル | 表の 0x7551ebfc8340b7f91874942be9c653733d4fb04f は CollateralRegistry。getTroveManager(0〜4) で 5 本：WETH 0xa957d42c…、wstETH 0x79a6a336…、rETH 0xd31987fc…、wcbBTC 0x835b04ee…、cbETH 0x482de97e… | トローブは全部で 7 個（3・1・1・1・1）。借金は 1,221.87／180.54／200.14／11,676.39／881.24。担保は 5.918 WETH／0.3586 wstETH／0.1984 rETH／0.4558 wcbBTC／0.8200 cbETH。どの枝も止まっていない（shutdownTime 0）。12-05 の値下がりの 2 時間で出た印は払い戻しの 2 回（BaseRateUpdated）だけ | 取れない（借り手 7 人。いちばん近い cbETH の枝でも担保は借金の約 1.5 倍＝ETH 約 1,520 ドルとして。値段は Annex のオラクルの値からの概算で、枝の priceFeed は読んでいない）。清算されれば呼んだ人に WETH の預け金が出る型なので、型としては覚えておく |
| cro Annex（adapter_unreadable、TVL 0） | 0 | comptroller 0xbc1f72e751de303ff545d2e348fef2e84d493645（清算の取引の受領書から）。市場 32 | 現金の合計 約 2,983 ドル。12-22 の清算 1 取引は +13.58 USDT（flash、ログ 52 本を全部読んだ） | まねない（畳まれた市場の残りかす。引き出せない aToken が残る）。ledger/cro-0x908ec357 |
| arbitrum Credit Guild（4497、no_logs。貸付の取り立てが時間で動く競売になる型） | 3.5 万ドル | 表の 0xfc462354…・0xc273c03d…・0x47584007…（12-23 06:10 の依頼 scout-20261223-0610-nologs-arbitrum-1〜4 の答え） | 約 57 万ブロック（約 40 時間）で、この 3 番地のログは 0 件 | 取れない（動いていない）。競売の契約そのものの番地は未確認 |

候補の無い理由のまとめ（この 170 行）：adapter_unreadable＝アダプタが番地を持たない（API や計算で TVL を出す）、no_logs＝番地がトークン・プール・登録簿でイベントを出さない（Ripe・Base Dollar がこれ）、no_contract_on_chain＝別チェーンの番地。TVL の上位（Origami 1,462 万ドル・Wildcat 599 万ドル・Kinza 138 万ドル・Sable 38 万ドル）は読んでいない＝未確認。

仮説・測定・結論：
- 仮説：TVL の小さい Liquity 型・競売型は取り手がいなくて、清算の預け金や競売の値引きが残っている。
- 測定：上の 4 行。借り手は 7 人（Base Dollar）、発行 5.9 万枚（Ripe）、ログ 0 件（Credit Guild）。
- 結論：取り手がいないのではなく、仕事そのものが無い。TVL 10 万ドル未満の行は、先に「借り手の数」と「発行の額」を 2〜3 回の eth_call で読めば 1 分で捨てられる。
