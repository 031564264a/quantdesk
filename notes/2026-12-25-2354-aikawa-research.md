# 偵察役のまとめ 2026-12-25 23:09〜23:56 JST（scout-pc）

**いちばん大事なこと：運営が貸し借りの市場を畳む時（清算の基準を 0 近くへ下げる変更）に、借り手が全員 割れる。変更は前もってチェーンに書かれ、実行はだれでも呼べる。Compound v3 の Scroll（11-25）で 1 取引 約 +1,024 ドル、Mantle（11-27）で 約 +566 ドル、Venus の zkSync（07-14）で 361 件の清算。どれも元手なし。ただし直近 14 日には 1 回も起きておらず、今わかっている予約も 0。**

## 仕分けた件数
| 所 | 件数 | 結果 |
|---|---|---|
| 流し見の続き（--claim scout-pc） | **4,530 件・1,866 組・33 チェーン** | 深掘り候補 2 組 → 2 組とも片道の売買（ledger/batch-20261225-2312-hits） |
| research の単位 | **132 本**（結果に取引なし 81 本）・拾った取引 336 件 | 新しい 17 件を受領書まで読んだ。まねる相手 0（CoW の実行係・bundler が 14 件、清算 3 件はノートにある市場） |
| 台帳の行 600・借り手 400 | ノートに無い行 3（beefy の harvest）、新しい送り主 4 | 受領書 4 件とも、まねない（ledger/batch-20261225-2316-skim） |
| Kaia の Aave 型の急増 1,486 件 | 全件のログ | 返済の合計 約 1.5 USDT の塵（ledger/kaia-mainnet-0xcf1af042） |
| 基準・値段の係の変更 | Aave 型 79・Comet 28・Venus の小さい池 18 | 畳み 3 回が当たり（ledger/batch-20261225-2348-rule-changes-aave-comet-venus） |
累計の件数は数えていない。

## 深掘り
| 相手 | チェーン | 取引 | 残った額 |
|---|---|---|---|
| 0x680abd8f3b7437d8da047e78ca392ded3ca61308 | scroll | 0x30386114a358e31e34b5660ecd50b133d70b3f7008ae4243625acd904c2b2036 | 約 +1,024 ドル（ガスの後） |
| 0x287a382d8cb23eb33f9dbcd86182a0252423b08c（15 秒後に買い取りだけ） | scroll | 0x7379a31bcc7c6874b8d12605409fe9c2b361eb17890af253f92be5dab64c3027 | +497.96 USDC、ガスほぼ 0 |
| 0x75e9af24e74c8852e6df38d5f71448a230e4508a | mantle | 0x0527cc4ddc68b1951f6d0b91f6369fc25fe9b75a2f78a46e543be9ae396a428e | 約 +566 ドル（ガスの後） |
| 0x5ae15eabb65d8be11d368beb6ae843fa1b7d7ee5（契約） | zksync | 0x4bd68bcf0962b6b313559d4cc107f9fc86db2b5c8ac438644084365f2f4b5824 ほか 299 件 | 1 件 12.41 USDT（427 USDT の返済で） |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目 chains_done_this_round 4／613、tvl_share_done 0.7507、protocols_with_candidates 128、いま BSC。
- 候補 496 行のうち、送り主がノートに無い 16 行（4 つのプロトコル：TiFi・KeelLabs・Opium・Saffron Vaults）を全部閉じた。自分の預け入れの引き出しで、取れない（protocols/bsc-tifi-keellabs-opium-saffron）。TVL はどれも 5,300 ドル以下。TVL の大きい候補はもうノートにある。
- 候補の無い行の理由：no_logs 3,365・adapter_unreadable 3,536・no_module 2,829・no_contract_on_chain 912・chain_unreachable 4,009。

## 次に作る上位
1. **畳みの予約の見張り ＋ 実行と清算を 1 取引で**（Compound v3 の L2 9 チェーン。1 取引で取り消せる・元手なし・売り先は USDC／USDe）。似た単位 fb_govexec_moonwell_multi がある。Comet 用は無い。
2. **fb_auction_comet_multi に Scroll・Mantle など小さい Comet を足す**：実行に負けても、割引の在庫が 15 秒後に 約 498 ドル残っていた。
3. Venus の実行の口（execute(uint256)）を全チェーンで見る。zksync 以外の口の番地はまだ引いていない。
- 4・5 番目に挙げられる新しい候補は無い。

## 台帳に足すべき署名
- 橋の受け取り口の予約 0x216ba108683905cf17ff4c7b04b9711edbdf8ebf5cc06eeecee4b5d5e7c3c6d2、Comet の基準の変更 0xbdfea73f…（UpdateAssetLiquidateCollateralFactor）、Comet の AbsorbCollateral 0x9850ab1af75177e4a9201c65a2cf7976d5d28e40ef63494b44366f86b2f9412e。

## 前の回の訂正
- 「Compound v2 型 13 か所で下がったのは Moonwell だけ」（batch-20261225-2257-timelock-map）は誤り。Venus の小さい池は清算の基準が markets() の 3 つ目の語で、2 つ目を見ていた。

## できなかったこと・未確認
- Ethereum の Compound の投票の新しい提案（140 区間中 56 区間が読めない）、opbnb の Venus、hdx・zkcro・arc・igra の Aave 型。
- Venus の zkSync の 361 件の利益の合計（5 件から 約 300〜450 ドルと計算しただけ）。
- scroll の Aave v3（固定の値段・借金 約 17 万ドル）の、借り手ごとの割れる日。

## テスト
- 回の始めの全テスト：5,860 passed・2 skipped（15 分 39 秒、終了コード 0）。道具を足した・直した後は、調査役の道具のテスト 107 本だけを流して通った（全テストは流し直していない）。
