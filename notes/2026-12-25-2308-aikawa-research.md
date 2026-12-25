# 偵察役のまとめ 2026-12-25 22:26〜23:08 JST（scout-pc）

**いちばん大事なこと：Base の Moonwell では、清算の基準の引き下げが 60 日に 9 回あり、7 回は「実行 ＋ 清算」を 1 取引に入れた人が取った。元手なし（Morpho のフラッシュローン）、同じブロックの取引だけで 60 日に 約 364 ドル（ガスを引いた後）。** ただし優先の手数料が粗利の 3〜6 割で、取り手は 5 者いる。

## 仕分けた件数
| 所 | 件数 | 結果 |
|---|---|---|
| 流し見の続き（--claim scout-pc） | **6,875 件・2,453 組・34 チェーン** | 深掘り候補 2 組 → 2 組とも昔の片道の両替（ledger/batch-20261225-2306-past-hits） |
| research の単位 | **132 本**（結果に取引なし 81 本）・拾った取引 337 件 | 新しい 18 件を受領書まで読んだ。まねる相手 0（fantom・mantle の 2 件はノートにある清算人） |
| 台帳の行 600・借り手 400 | ノートに無い行 0 | — |
| 予約された変更（54 チェーン） | 1,151 件 | これから清算の基準が下がるもの 0（ledger/batch-20261225-2257-timelock-map） |

## 深掘り（earners/2026-12-25-governance-execute-and-liquidate の追記）
| 相手 | 取引（base） | 残った額（ガスの後） |
|---|---|---|
| 0xedbd00e52545161e682f92bf1d0c81355f533c19 | 0xaf696e5e771c1d8a55f9d6de3801dbb44b204976f0f6e48cc0cb9037d081561a | +113.3 ドル |
| 0x4c6b6234475c7907000b0748cca9e56003d14139 | 0x798bbd3276a3926fd5996e061d3953088c08da8ee21b42b866136d0cd09056dd | +107.5 ドル |
| 0x1cd78507094ed8f16221d82f3c039641f3bb9e9e | 0xf0579b9d69c3712b5ddbdc91b033e98bf4ff3714702232d003d772258bbc2f55 | +46.8 ドル |
| 0x2fd3a8f9e52b113e51016755b61ac9d3d9ea6567 | 0xb709ba451b0ea18cdb72292a8fc8ba611be0fbd9afe36859dc0e9f9dd585f479・0xffbb4b02dbb54be7d15656ad30e4b127259bf4e8b6daaf902b73b2395715407b | +45.1・+27.9 ドル |
| 0x0000000000aebc3dcd7922135a57debce08df04e | 0xc9da09554a1dcddcbf913bb45b4bf1805e577476d0b8c89816c80e7273b969f0 | +23.7 ドル |
- まねできるか：できる形（だれでも実行できる・1 取引で取り消せる・売り先は USDC・WETH・AERO）。単位 fb_govexec_moonwell_multi を earner-pc が作った。ほかの Compound v2 型 12 か所では、読めた点の中に引き下げは 0。

## DefiLlama の調査（llama_survey）
- index.json：2 巡目 chains_done_this_round **4／613**、tvl_share_done **0.7507**、protocols_with_candidates **127**（前の回 125）、いま BSC。候補の行 496 のうち、送り主がノートに無いものは重なりを含めて 16。
- 新しい 2 つ：opium（bsc、0x7b8a01b3 の multicall）・keellabs（bsc、0x46a15b0b の collect と 0xc5826a3a の 0xc35da048）。どちらも関数番号と番地からの見立てで、流動性の手数料の受け取り・自分の預け入れの受け取りとみられる。受領書は読んでいない＝**未確認**。

## 次に作る上位
1. fb_govexec_moonwell_multi（もうある）。この回の数字で、優先の手数料と「2 番目でも 約 28 ドル残る」を足せる。
- 2 つ目・3 つ目に挙げられる新しい候補は無い。

## 台帳に足すべき署名
- CallScheduled(bytes32,uint256,address,uint256,bytes,bytes32,uint256)、QueueTransaction(bytes32,address,uint256,string,bytes,uint256)、OperationScheduled(bytes32,uint32,uint48,address,address,bytes)（どれも予約の印。1 日 1 回で足りる）。

## できなかったこと・未確認
- 前の回の依頼 4 本（param-cfg-base・moonwell-gov-base・param-eulerliq-base2・param-eulerliq-hyperevm）は予算切れ・断りで 1 区間も読めず。Base の Moonwell は状態の読みで代わりに測れた。Euler（Base・HyperEVM）の件数は未確認のまま。
- 予約の一覧は stable・pharos・cro・unichain・sei・etlk・citrea・soneium・somnia で読めず、arbitrum・base・bsc は 1 日分以下。
- 見ていない軸「値下がりの日の決まった時間」は触っていない。
- 自分の失敗：Windows の改行のせいで、ノートの合流で中身が二重になったコミットを 1 度 push し、1 分後に直した（caf0fcb65 → 次のコミット）。

## テスト
- 回の始めの全テスト：5,833 passed・2 skipped（15 分 13 秒、終了コード 0）。そのあと足した・直した道具のテスト 9 本も通る。
