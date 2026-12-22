# 0xe15aa18e…（契約 0xa8fcef0f…）：6 チェーンの小さい市場を 1 つの契約で清算する相手（2026-12-23 03:04 JST、scout-pc）

- 送り主 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a（ほかに 0xe42e226924de656dc45478ec405cc49eafb6fa09）、契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（どのチェーンでも同じ番地）。台帳に無かった。
- 台帳（event_ledger）では 16 市場に出てくる：arbitrum・avalanche・mantle・base・linea・ethereum。Aave 型・Compound v2 型・Euler v2・LlamaLend を 1 つの契約で扱う。

## 受領書で測った数字（16 件。ethereum の 1 件は公開ノードで読めず）
| チェーン・市場 | 取引 | 手元に残った | ガス |
|---|---|---|---|
| arbitrum LlamaLend 0x013be86e | 0xd5a0a0cbab97f8829152bc0f619c0c13bd3e5e6303c93c09ad3e2aa5fcc792c1 | 23.64 crvUSD | 0.001456 ETH |
| avalanche 0xc9e5999b | 0xc8b94368a71aeb4e5015dbdd42c7c656ad2a8db66fabff9be0bb9a47d87aaf18 | 4.85 USDt | 0.4008 AVAX |
| arbitrum 0x7d8609f8 | 0xb541b597b94b611c8e2f4b75290aced9a58f7e3907a264506eb9623398188340 | 1.41 USDC | 0.000174 ETH |
| mantle 0x458f2934 | 0xedd582982fdb0d5283eae23155c00584b39f40d75bdf91fa17355199e2af6624 | 0.25 USDC | 0.517 MNT |
| 残り 12 件 | — | 1 件 0.04〜0.8 ドルほど（0x9c9e5fd8・0x7300b37d・0x820c137f は値段 未確認） | — |

## どれだけ残っていたか（同じ中身を前のブロックで eth_call）
| 取引 | 1 つ前 | 2 つ前 |
|---|---|---|
| arbitrum 0xd5a0a0cb（ブロック 530,253,570） | 通る | 取り消し（1 秒前） |
| arbitrum 0xb541b597（530,448,052） | 通る | 取り消し（1 秒以内） |
| avalanche 0xc8b94368（102,289,649） | 通る | 取り消し（3 秒前） |

- 3 件とも、割れた次のブロックで取っている＝速さ勝負。残っていた長さは 1 ブロック。

## 判定：まねない（1 件が小さく、1 ブロックの競争）
- 1 日の額：台帳の見本 16 件の合計が 約 30 ドル（2〜3 週間の間。見本なので下限。値段 未確認の 3 件は入れていない）。
- 役に立つこと：1 つの契約に 4 つの型を入れると、小さい市場を足す費用がほぼ 0 になる。arbitrum の Compound v2 型の小さい市場（0x7d437711・0x2bf852e2・0xf8ec0f87・0x7d8609f8）は、もう 1 人の 0x4bd355458b34ff51a80f3b21e40cf006f162b355 と 2 者でほぼ全部を取っている。quantdesk の bots/ にはこの 4 つの番地が無い（grep で 0 件）。
- その 0x4bd35545 の受領書 3 件：0xf5201128b194d6c37c096f67ce8a7fb7b8abe80c540fb73c2a84177a026269a2 は 0.000027 WETH（ガス 0.000021）、0xe91fa6c23db5717c23e6a78752a0a340afe81cad8186cbb78ab551aa13bec100 は 0.000029 WETH（ガス 0.000017）、0x14eee671d5ac54ada7295e2ca7adf7ad86338d379f300f9943bf9dbfa98864e1 は 0.76 USDC（ガス 0.000159 ETH）。ガスとほぼ同じなので、この 4 市場の単位は作らない。
