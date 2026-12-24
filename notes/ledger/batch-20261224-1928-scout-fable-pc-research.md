# research の単位の答えの仕分け（2026-12-24 19:28 JST、scout-fable-pc、tools/scout_batch_classify.py）

これは候補であって稼ぎ手ではない。受領書（サーバーの答え）の差し引きで仕分けた。

## scout-fable-20261224-1840-research-*（base・ethereum・optimism・sonic）

判定ごとの組数：深掘り候補 1、値段待ち（swap） 7、まねない（増えない） 12

仕分けた取引 33 件（答え 4 件）、送り主×呼び出し先 20 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ethereum | 0x4c521367 | 0x9008d19f | 2 | loop_pos2 | USDT+2.105 WETH+0.2271 | 0.000914 | 0x13d79a0b | 0x35656da2788a73fc… |
| 値段待ち（swap） | base | 0x0f0067cd | 0x0b0b18ef | 4 | swap4 | USDC-1480 WETH+1.406 | 2.61e-05 | 0xfd66ae06 | 0x00c35d230af0bc34… |
| 値段待ち（swap） | ethereum | 0xa7842153 | 0x9008d19f | 2 | loop_pos1 swap1 | USDC+7 WETH+0.0004018 | 8.8e-05 | 0x13d79a0b | 0x2cae278d7d6fe58e… |
| 値段待ち（swap） | ethereum | 0x38e59dcc | 0x9008d19f | 2 | swap2 | USDC-3.983 USDT+2.956 WETH+0.0007446 | 6.59e-05 | 0x13d79a0b | 0x2feb6b690e402fa6… |
| 値段待ち（swap） | optimism | 0xf621c9e6 | 0x9ee35bf1 | 3 | swap3 | USDC-23.21 | 4.59e-07 | 0xa026383e | 0x47f9a80d54899484… |
| 値段待ち（swap） | optimism | 0xb95cfffa | 0x9ee35bf1 | 1 | swap1 | WETH+0.03432 | 6.64e-07 | 0xa026383e | 0x0aa595800700c917… |
| 値段待ち（swap） | sonic | 0x4cd934be | 0x6abc9355 | 2 | swap2 | - | 0.0293 | 0x2f139e4f | 0xae2bc64b83ab4499… |
| 値段待ち（swap） | sonic | 0x90fd8f2f | 0x6131b5fa | 1 | swap1 | - | 0.0115 | 0xe21fd0e9 | 0x7b45bd9f2b076ae2… |
| まねない（増えない） | base | 0x4b5c33c3 | 0x5ff137d4 | 2 | flat2 | - | 2.89e-05 | 0x1fad948c | 0x27f50dec6b7483df… |
| まねない（増えない） | base | 0xa690a888 | 0x0b0b18ef | 1 | flat1 | - | 6.63e-06 | 0xfd66ae06 | 0x04346a61d6dfc802… |
| まねない（増えない） | base | 0xdda74ef5 | 0x4337084d | 1 | flat1 | - | 1.83e-06 | 0x765e827f | 0x08369ba146ff638e… |
| まねない（増えない） | base | 0xbdbebd58 | 0x5ff137d4 | 1 | flat1 | - | 1.13e-05 | 0x1fad948c | 0x57c63b42e7a527b2… |
| まねない（増えない） | base | 0x2a65e8f8 | 0x5ff137d4 | 1 | flat1 | - | 1.05e-06 | 0x1fad948c | 0xa7e6253858ac03d6… |
| まねない（増えない） | base | 0xd710b643 | 0x5ff137d4 | 1 | flat1 | - | 1.04e-06 | 0x1fad948c | 0xb4b6a6791a5a479a… |
| まねない（増えない） | base | 0x0873e70a | 0x00000000 | 1 | flat1 | - | 6.67e-06 | 0x765e827f | 0xeb3ea1dda726ed5e… |
| まねない（増えない） | ethereum | 0x43372863 | 0x00000000 | 2 | flat2 | - | 7.12e-05 | 0x765e827f | 0x22094a3d2beeaab7… |
| まねない（増えない） | ethereum | 0x49406f6d | 0x9008d19f | 2 | loop_pos2 | USDC+0.001732 USDT+0.05153 | 0.000141 | 0x13d79a0b | 0x7abca121a9c710c0… |
| まねない（増えない） | ethereum | 0x4337765e | 0x00000000 | 2 | flat2 | - | 0.000124 | 0x765e827f | 0x86dc661d8eb558bf… |
| まねない（増えない） | ethereum | 0x7f078b62 | 0x4337084d | 1 | flat1 | - | 6.57e-05 | 0x765e827f | 0xc48fa5da97e70d97… |
| まねない（増えない） | ethereum | 0x43373bef | 0x4337084d | 1 | flat1 | - | 2.85e-05 | 0x765e827f | 0xec8f900bc66d262a… |


深掘り候補の 1 組（ethereum 0x4c521367… → 0x9008d19f…）は CoW の決済契約を呼ぶ solver（保証金つきの登録制）＝まねない。

## earner-fable-pc-20261224-1850-research-*（bsc・linea）

判定ごとの組数：値段待ち（未知トークンが増える） 11、値段待ち（swap） 1、まねない（増えない） 8、まねない（公開の入口の利用者） 1

仕分けた取引 41 件（答え 2 件）、送り主×呼び出し先 21 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（未知トークンが増える） | linea | 0xe15aa18e | 0xa8fcef0f | 5 | loop_pos5 | - | 0.00352 | 0x64fca00d | 0x10232e8742e2f15a… |
| 値段待ち（未知トークンが増える） | linea | 0xfe836081 | 0x8d0c75c3 | 4 | loop_pos4 | - | 0.00103 | 0xf183befe | 0x67ca49709b4005cf… |
| 値段待ち（未知トークンが増える） | linea | 0xfbca79b9 | 0x8bc0399d | 3 | loop_pos3 | - | 0.000825 | 0x8e4e8e0c | 0x4d9903321aa65936… |
| 値段待ち（未知トークンが増える） | linea | 0x73f7a952 | 0x429b6057 | 2 | loop_pos2 | - | 0.000245 | 0xa0efadc4 | 0x4d18e1e895f00abb… |
| 値段待ち（未知トークンが増える） | linea | 0x327d8103 | 0x8bc0399d | 2 | loop_pos2 | - | 0.000304 | 0x8e4e8e0c | 0x91e559b017829207… |
| 値段待ち（未知トークンが増える） | linea | 0xe805c273 | 0x7eaa6066 | 2 | loop_pos2 | - | 0.000781 | 0x00000000 | 0xd04a7dacf972b600… |
| 値段待ち（swap） | linea | 0xaff2e236 | 0x80e38291 | 1 | swap1 | - | 7.59e-06 | 0x2cc4081e | 0x1a6326227c377bac… |
| 値段待ち（未知トークンが増える） | linea | 0x62b91f54 | 0x7eaa6066 | 1 | loop_pos1 | - | 0.000665 | 0x00000000 | 0x35322e9506cb9aec… |
| 値段待ち（未知トークンが増える） | linea | 0x9f0e54b7 | 0xc89c3286 | 1 | loop_pos1 | - | 0.000296 | 0x00000000 | 0x8c16d86a2dc3a08f… |
| 値段待ち（未知トークンが増える） | linea | 0xaff2e236 | 0x81d40f21 | 1 | loop_pos1 | - | 6.64e-06 | 0x57ecfd28 | 0x97045ea7e6fdc62f… |
| 値段待ち（未知トークンが増える） | linea | 0x81d322e4 | 0xc89c3286 | 1 | loop_pos1 | - | 0.000228 | 0x00000000 | 0xb16bc7efa2ed5ea9… |
| 値段待ち（未知トークンが増える） | linea | 0x80312e57 | 0x7eaa6066 | 1 | loop_pos1 | - | 6.48e-05 | 0x00000000 | 0xce0f2abf9df3ed6c… |
| まねない（増えない） | bsc | 0x9999b0cd | 0x9999b0cd | 1 | flat1 | - | 0 | 0xd4d6ab16 | 0x4eb07bf7f9e894b4… |
| まねない（公開の入口の利用者） | bsc | 0x1bfa93d9 | 0xb300000b | 1 | swap1 | USDT+1.62 | 3.61e-05 | 0x810c705b | 0xadfafd464c5f08ac… |
| まねない（増えない） | linea | 0x742d99cb | 0x5aec9ab7 | 4 | flat4 | - | 0.0185 | 0x00000000 | 0x46c8789985fb369a… |
| まねない（増えない） | linea | 0xde0a99fb | 0x8e595231 | 3 | flat2 loop_pos1 | - | 0.00174 | 0x00000000 | 0x24b72b4ab165c85f… |
| まねない（増えない） | linea | 0x88d9305e | 0xe5f6792b | 3 | flat3 | - | 0.000158 | 0xf056eaaa | 0x3125316d348e2def… |
| まねない（増えない） | linea | 0xb80f648a | 0xc89c3286 | 2 | flat2 | - | 0.000817 | 0x00000000 | 0x3e97e684b990835d… |
| まねない（増えない） | linea | 0xe4c7d02a | 0xc8dedc1c | 1 | flat1 | - | 0.000567 | 0x8fda4305 | 0x0ecf92d9521867ff… |
| まねない（増えない） | linea | 0xb51baba5 | 0xec84fe8e | 1 | flat1 | - | 0.00156 | 0x00000000 | 0x801f67efcbd53ec3… |
| まねない（増えない） | linea | 0x00c38fc5 | 0xc89c3286 | 1 | flat1 | - | 0.00032 | 0x00000000 | 0xdb27d461b86c5313… |

