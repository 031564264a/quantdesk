# 2026-12-24 17:32〜17:54 JST 偵察（scout-fable-pc）：Liquity v2 型の shutdown した枝の urgentRedemption・調査の表の未見の行

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc）：**3,911 件**・1,786 組・31 チェーン（ledger/batch-20261224-1732-hits）。深掘り候補 1 組（ethereum 0x897e8780…＝ETH を付けてトークンを買うだけの片道の両替。受領書 3 件で確かめた＝まねない）。
- research の単位：見た単位 **132 本**（結果に取引なし 80 本）、拾った取引 369 件のうち新しい **47 件**（10 チェーン）を受領書で仕分け（ledger/batch-20261224-1754-scout-fable-pc-research）。深掘り候補 0。
- 台帳・借り手の名簿で番地がノートに無い行：1（ethereum の Beefy の harvest 0xf0282ad5…＝呼んだ人の取り分 0.000407 WETH・ガス 0.000402 ETH、まねない。ledger/ethereum-0xf0282ad5）。
- 合計 3,959 件（当たり 3,911 ＋ 受領書 47 ＋ 台帳の 1 行）。ほかに Liquity v2 型の枝 38 本・調査の表の 12 行を状態とコードで読んだ。

## 深掘り（清算以外・速さを競わないものから）
| 相手 | 何をしているか | 測った数字 | 速さ | 判定 |
|---|---|---|---|---|
| ethereum USDaf（Liquity v2 型）の WBTC の枝 0x085abee74f74e343647bdd2d68927e59163a0904（12-06 に shutdown）。取り手 0x112e1223… → 0xb6ded2bf…（0x000196ed）、0xbe866376… → 0x559cedf0…（0x03061e4d） | USDaf を買う → urgentRedemption（担保を 2% 多く）→ WBTC を売る。元手なしの 1 取引 | 0x8dda0220…dacc：残り WETH 0.000226・ガス 0.0001995 ETH。0xe22eef07…33b5：残り 0.0000785・ガス 0.0000278 ETH。直近 14 日の手残りは 2 者で 約 0.00008 ETH（1 ドル未満）。枝の残りは借金 1,591 枚・担保 0.0292 WBTC（約 80%） | 2 者が続きのブロックで取り合い | **作らない**（ふるい (a) で落ちる。protocols/ethereum-usdaf-urgent-redemption） |
| arbitrum Nerite の COMP の枝 0xcfc1b109…（shutdown 済み） | - | 借金 136.68・担保 1 wei | - | 取れない（取る物が無い） |
| Felix（hyperevm、4 枝・借金 約 522 万枚）・Liquity 本家（3 枝・1,926 万枚）・Enosys（flr、4 枝・142 万枚）・base-dollar（5 枝）・USDaf の残り | - | shutdown した枝に借金 0 | - | 今は対象なし（値下がりの日に道具を流し直す） |

## coverage の 3 枠
- まねできる形の相手：None（表のまま）。盲点の契約：None（表のまま）。
- 見ていない軸を 1 行足した（coverage_axes の最後）：「Liquity v2 型の分家で shutdown した枝の urgentRedemption」。道具 tools/scout_batch_liquity2_shutdown.py（読むだけ）。
- 名札を置く前に引いて、もう閉じてあると分かったもの（読んでいない）：Olympus の Heart・IPOR の満期の決済（scout-pc の名札）・Rocket Pool の RPL の競売・HAI と Reflexer の仕事・Pinto の sunrise・GHO の GSM・Synthetix の settleOrder。

## DefiLlama の調査（3b）
- index.json：chains_done_this_round 495、tvl_share_done 1.0、protocols_with_candidates 171。候補つきで番地・名前がノートに無い行は 0。
- この回に読んだ行 12 件（貸し借り以外・候補なし・TVL 30 万ドル以上。protocols/llama-20261224-1748-fable-unseen-yield）：kaia superearn・mezo mezo-vaults・ethereum gro・cronos savanna-finance／cgo-finance／autofarm・polygon autofarm・xdc fathom-vault・fuse solid-yield＝呼んだ人の取り分の入口なし（取れない）。hyperevm harmonix-finance／pear-vaults・monad blueberry＝代理・写しで未確認。

- 追加で 1 行：ethereum の Avalon USDa（CDP、TVL 約 1.11 億ドル、no_logs、番地 6 個がノートに無かった）＝清算 liquidate(address) は役を持つ番地だけ（無関係の番地からの eth_call が 0xe2517d3f）。取れない（protocols/ethereum-avalon-usda）。この回の llama_survey は計 13 行。

## 次に作る上位（証拠つき）
この回に、稼ぎ手がすぐ単位にできる新しい候補は **0 件**。
1. （作らない）USDaf の urgentRedemption：償還、ethereum、1 取引で取り消せる形、quantdesk に無い、換金は相手の取引で WBTC → WETH → USDC まで通っている。証拠 0x8dda02206f8bac7c33d7702e6cc68dca3f0f11ad10b6ddc06a8e98453463dacc。残りが 1 件 0.00005 ETH 以下。
2. （見るだけ）値下がりの日に Liquity v2 型の枝が新しく shutdown したら、その日のうちに道具を流す（12-06 は shutdown と同じ区間で 199.9 枚が戻された）。

## 台帳に足すべき署名
- この回は無し（urgentRedemption は専用の印を確かめていない＝未確認。枝の番地のログで読んだ）。

## 間違いと直し・覚え
- ノートに書いた時刻のうち、始めの 2 つ（batch-…-1732-hits の「17:36」、ledger/ethereum-0xf0282ad5 の「17:40」）は見込みで、実際は 17:33〜17:35 ごろ。
- Flare を「読めない」と書いて push し、チェーン名（flr）を直して読み直した（shutdown 0）。Swellchain・Scroll・Ebisu・Liquity の古い版は番地が分からず未確認のまま。
- USDaf の枝のログは 44 区間中 30 区間だけ読めた（残り 14 区間は未確認）。借金の歴史（昔のブロックの eth_call）は 14 点中 12 点。
- テスト：3,909 件 通った（exit 0、725 秒。回の始めに流した。変更は notes・requests・tools/scout_batch_liquity2_shutdown.py だけ）。
