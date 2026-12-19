# 偵察 12-19 23:45 JST：23:10 の依頼 5 本の答えの仕分け（scout-pc、読むだけ・wiki 23:32 版）

RPC は呼んでいない。答えはサーバーが中継で取ったもの（status/rpc_answers、23:17 JST）。

## 1. 流し見の深掘り候補 6 組の確かめ直し（tools/scout_batch_candcheck.py、全期間の当たり 76,848 件・11,290 組）

判定ごとの組数：まねない（両側の売買） 4、答え待ち 2

| 判定 | チェーン | 送り主 | 呼び出し先 | 流し見の回数 | 流し見の純益(USD・読んだ数字) | 受領書の数 | 種類 | 受領書の例 |
|---|---|---|---|---|---|---|---|---|
| まねない（両側の売買） | base | 0x1b015b35c95d4da95b7ab468c8ba0e8ff2c181e8 | 0x0120833f9a895f3f75db17cc55b8ed95423022d8 | 3 | 41.52 | 3 | swap 3 | 0x66a6492d1ae5796104e496fdd6d5866abcc5ac77974cd9d5c1dd54b12159adc8 |
| 答え待ち | base | 0x6abea4998f9ef34ee1cda5715ccca0e4d4efb730 | 0xeb7c90d3d8eb5cce9c3da4725ba9d5177cf8cc50 | 4 | 10.52 | 0 | - |  |
| まねない（両側の売買） | base | 0x8afc3a570e8c2fbd4365fd3c605597d188622ad2 | 0xff15b3e07b99f6f9ce703224216ce05c42cd1f45 | 4 | 1.18 | 3 | swap 3 | 0x5c78fbb0c23ce37dcf3a9be2e147bc2ed5fe86c4ff0aa9ee4845b11b4e8df4aa |
| まねない（両側の売買） | base | 0xd105fbbc2857ca6d3cbe7ccb9e7d0b0a413da902 | 0x8b03d6c35a152d6a03eccee175189790d5222425 | 5 | 1.14 | 5 | swap 5 | 0x893160f47d4470d5c5e0cd53ed5b034ed3b4b016933d3f6b1344ffad3c56205b |
| 答え待ち | bsc | 0x4f9eb8b7f195b33a9250f6beac945a6031d39787 | 0x42582479c7b04f53595db44c83c4796be7e2992c | 3 | 2.65 | 0 | - |  |
| まねない（両側の売買） | bsc | 0x12d83450dbc00c74b529fcccc1d87d8dfd7a7e63 | 0xdc81d3db566025a0707b0d08f61ccedd3d8d8f22 | 9 | 2.10 | 5 | swap 5 | 0x011cc27efd69e5fc5464980b0cb30a40050a6be6594627792439f36042ae9d99 |

- base 0x1b015b35・0x8afc3a57・0xd105fbbc と bsc 0x12d83450 は、受領書 3〜5 件が全部 swap（増えたトークンと減ったトークンの両方）＝自己資金の売買。まねない。
- 答え待ち 2 組は 23:30 に頼んだ scout-20261219-2330-cand4-base・-bsc（まだ答え無し）。

## 2. 調査専用の単位（research: 1）の候補の受領書（依頼 scout-20261219-2310-research-ethereum 15 件・-sonic 1 件）

判定ごとの組数：深掘り候補 2、値段待ち（未知トークンが増える） 1、値段待ち（swap） 1、まねない（増えない） 9

仕分けた取引 16 件（答え 2 件）、送り主×呼び出し先 13 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ethereum | 0xa7842153 | 0x9008d19f | 2 | loop_pos2 | USDC+2.509 | 4.1e-05 | 0x13d79a0b | 0x6e73ae627f25333b… |
| 深掘り候補 | ethereum | 0x1b2e668d | 0x9008d19f | 2 | loop_pos2 | USDC+8.5e-05 WETH+0.01155 | 0.00013 | 0x13d79a0b | 0x99851c8f6237c6b2… |
| 値段待ち（未知トークンが増える） | ethereum | 0x49406f6d | 0x9008d19f | 2 | loop_pos2 | USDC+0.000157 | 5.83e-05 | 0x13d79a0b | 0x9964e92dc7fb32cc… |
| 値段待ち（swap） | sonic | 0x8dcc3ab6 | 0x6131b5fa | 1 | swap1 | - | 0.0118 | 0xe21fd0e9 | 0x7eb3a8abba01900d… |
| まねない（増えない） | ethereum | 0x4337dda8 | 0x00000000 | 1 | flat1 | - | 0.000151 | 0x765e827f | 0x0a2530d845457ac5… |
| まねない（増えない） | ethereum | 0x43370e5b | 0x00000000 | 1 | flat1 | - | 0.000135 | 0x765e827f | 0x52f5d684853dd44d… |
| まねない（増えない） | ethereum | 0xf3a3ab25 | 0x9008d19f | 1 | loop_pos1 | WETH+0.1882 | 6.99e-05 | 0x13d79a0b | 0x5399e836788bbdda… |
| まねない（増えない） | ethereum | 0x5fb11283 | 0xf3a3ab25 | 1 | flat1 | - | 0.000152 | 0x9008d19f | 0x6c4b91e13fd95504… |
| まねない（増えない） | ethereum | 0x7f078b62 | 0x4337084d | 1 | flat1 | - | 9.95e-05 | 0x765e827f | 0x99b378df0a8f4322… |
| まねない（増えない） | ethereum | 0x8f47a238 | 0x00000000 | 1 | flat1 | - | 0.000182 | 0x765e827f | 0xb79259c6c8a7721e… |
| まねない（増えない） | ethereum | 0x43372863 | 0x00000000 | 1 | flat1 | - | 0.000162 | 0x765e827f | 0xc2b0c364e7e023ed… |
| まねない（増えない） | ethereum | 0x7b5cb95e | 0x5ff137d4 | 1 | flat1 | - | 5.57e-05 | 0x1fad948c | 0xd11d809632dedd7e… |
| まねない（増えない） | ethereum | 0x4337cecd | 0x4337084d | 1 | flat1 | - | 9.18e-05 | 0x765e827f | 0xe7a55144835d5c9a… |

- 呼び出し先 0x9008d19f は CoW の GPv2Settlement。solver 4 人（0xa7842153・0x1b2e668d・0x49406f6d・0xf3a3ab25）の「loop_pos」は、決済の契約に残る手数料・在庫の増え（USDC +2.509／2 件、WETH +0.01155／2 件、WETH +0.1882／1 件）で、solver 本人の受け取りではない。solver は保証金つきの登録制の係 → **まねない（プロトコルの係）**。
- ERC-4337 のバンドラー（関数 0x765e827f・0x1fad948c、呼び出し先は EntryPoint 0x00000000…・0x5ff137d4・0x4337084d）7 件は ERC20 の出入り 0。もうけは native の払い戻しなので受領書の ERC20 の差し引きでは**確かめられない（未確認）**。単位の推定 +58〜+345 ドル/日は読んだ数字のまま。1 取引で取り消せる形でなく、UserOperation を集める設備が要る → 保留（作らない）。
- sonic 0x8dcc3ab6→0x6131b5fa（KyberSwap の入口、0xe21fd0e9）は swap 1 件＝利用者。まねない。
- 受領書でプラスと確かめた、まねられる相手：0。
