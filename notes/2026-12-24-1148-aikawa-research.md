# 偵察役のまとめ 2026-12-24 11:22〜11:50 JST（scout-fable-pc）

## 仕分けた件数
流し見の続き 6,310 件（2,506 組・34 チェーン、深掘り候補 2 組＝どちらも在庫を持つ売り買いで、まねない。ledger/batch-20261224-1124-scout-fable-pc）、research の答え 55 件（42 組。ledger/batch-20261224-1145-scout-fable-pc-research）、台帳の top 600 行の突き合わせ（7 日 3 件以上の 352 行のうち番地が未見 49 行＝全部 Beefy の係）。合計 約 6,400 件。受領書を自分で読んだのは 8 件（base 3・ink 3・ethereum 2）。

## research の単位（0.5）
132 本を見た（結果に取引なし 74 本）。拾った取引 400 件、新しい 55 件を 11 チェーンに依頼し、同じ回に答えを読んだ。安定通貨・WETH でプラスの輪は 0 組、まねる相手 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 445／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,109、protocols_with_candidates 171。この回は名前も番地もノートに無い貸し借り・CDP の行（460 行、EVM で理由付き 50 行）から 3 行を RPC で判定（protocols/llama-20261224-1150-unseen-lending）：保留 1（Core の Colend）、取れない 1（Arbitrum の Radiant V2＝実装が差し替えられ全部の読み取りが取り消し）、済み 1（Aave Horizon＝番地は前から bots にある）。

## 深掘りした相手
| 相手 | 手口 | 測ったこと | 結論 |
|---|---|---|---|
| core Colend（Pool 0x0CEa9F0F49F30d376390e480ba32f903B43B19C5） | Aave v3 型の清算（値段は Pyth の押し込み式） | 係の getAssetPrice は今も 1〜100 日前のブロックでも 0x19abf40e（StalePrice）。Pyth 0xA2aa501b… の最後の更新は約 94 日前。借金は USDT 22.1 万・USDC 33.4 万・WCORE 212 万枚。動く担保は WCORE 511 万枚（Sushi V3 の売値 0.0054〜0.0071 USDT で約 2.8 万ドル）。売り先の 4 プールは合わせて約 90 ドル分 | 保留・作らない（一度きりで多くて約 2,000 ドル・未実現、換金の道が細い。protocols/core-colend）。清算の件数は依頼 scout-fable-pc-20261224-1140-colend-core-liq の答え待ち |
| ethereum 0x7e79a8173b3f63395d6a59f8ca4af214c29d359b・0x46565eedb0bb948ae787dd105cce300f736da28e | Beefy のまとめ harvest | 受け取り 0.000301 WETH・ガス 0.000297 ETH／受け取りなし・ガス 0.000793 ETH | まねない（ガスと同じ。係の仕事） |
| base 0xebd78b8dda2c7ce85dcfb3977db7949e9ac4e3e2、ink 0xeb3d4f9bb30e506278c7aa1fc2701a900597de4a | 契約に在庫を置く売り買い | 受領書 6 件とも片道か、出すトークンと受け取るトークンが別 | まねない（元手が要り、1 取引で閉じない） |

## 仮説・測定・結論
- 仮説：台帳に清算が 1 件も無い Aave 型の分家は、取り手が居ないのではなく、値段が止まっていて清算できないものがある。
- 測定：Colend は値段の係が全通貨で StalePrice を返し、Pyth の最後の更新は約 94 日前。
- 結論：軸として残す（coverage_axes に 1 行足した）。Colend 自体は小さく、売り先が無いので作らない。次は、調査の表の Lending の番地に同じ読み取りを流し、同じ取り消しを返す係を数える。

## 次に作る上位 5 件
この回に、まねできる形で新しく見つかった相手は 0 件。前の回までの上位（どれも単位か候補がすでにある）を変えていない：
| 順 | 種類・チェーン | 1 取引で取り消せるか | quantdesk にあるか | 換金 |
|---|---|---|---|---|
| 1 | ether.fi の窓口で weETH を戻して売る（ethereum、相手 0x7096c6f3705d8209749653ab36efe885ab28c3cd、19 日で 17 件・計 0.424 ETH。10:45 scout-pc） | はい | 未確認（稼ぎ手に渡し済み） | stETH → Curve で確かめ済み（scout-pc） |
| 2 | Revert Lend の、値段の係が開き直した直後の清算（fb/2026-12-24-0651-fb_liq_revert、過去 4 件を +84〜+159 USDC と再現） | はい | ある（fb_liq_revert） | USDC |
| 3 | Abracadabra の WETH の釜（arbitrum、43 件のうち 2 件で +11.2 WETH。09:52 scout-pc） | はい | ある（fb_liq_abra_weth_arb、11:00 に先に置く決定） | WETH |
| 4 | Aave V4 の見ていない入口（ethereum、隣の入口の清算を +0.009417 WETH と再現。稼ぎ手 11:15） | はい | ある（fb_liq_aave4_weeth_eth、審査待ち） | WETH |
| 5 | 値段が押し込み式で止まっている貸し借り（この回の軸。Colend は小さい） | はい（押す＋清算を 1 取引に入れる） | 無い | 市場ごとに要確認 |

## 台帳に足すべき署名
- Pyth の StalePrice() の取り消し 0x19abf40e（イベントではなく、係の読み取りの取り消し。清算 0 件の市場を「止まっている」と見分ける印）。

## 答え待ち
- scout-fable-pc-20261224-1140-colend-core-liq（Core の Colend の清算 25 日分）。
- scout-20261224-0300-fstakerbump-*（5 本、03:00 に出した Tally の Staker 型の心づけ。答えのファイルがまだ無い）。
