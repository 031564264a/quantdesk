# 流し見の深掘り候補の確かめ直し（2026-12-19 23:55 JST、tools/scout_batch_candcheck.py、wiki 23:48 版）

読むだけ（RPC は呼んでいない）。全期間の当たり 77,243 件のうち深掘り候補 6 組を、届いている受領書の答えと突き合わせた。答え待ちの 4 組（polygon・base・bsc・hemi）は scout-20261219-2355-cand5-* で依頼済み。

判定ごとの組数：答え待ち 5、まねない（両側の売買） 1

| 判定 | チェーン | 送り主 | 呼び出し先 | 流し見の回数 | 流し見の純益(USD・読んだ数字) | 受領書の数 | 種類 | 受領書の例 |
|---|---|---|---|---|---|---|---|---|
| 答え待ち | polygon | 0xf9d37c9b72fc5a84f8b03cd1210e7dd403d722d1 | 0x1b47e9b128e6b671edebfb2cac23dd3efc40d814 | 3 | 14.91 | 0 | - |  |
| まねない（両側の売買） | base | 0x6abea4998f9ef34ee1cda5715ccca0e4d4efb730 | 0xeb7c90d3d8eb5cce9c3da4725ba9d5177cf8cc50 | 4 | 10.52 | 2 | swap 2 | 0xf35bc74e00e35a0c801e7f2a1b2f6259deac221419c81df8503eac4c029f0dd3 |
| 答え待ち | base | 0x03a76cd88814c9fcf57d12d7c1c0e2969e613e31 | 0x136fa0014ae457d43f38c0b89a041249489bb74f | 3 | 5.37 | 0 | - |  |
| 答え待ち | bsc | 0xad79d89add9781f3f9469d0ca99cb11e8627fd81 | 0xf09541b6bd516f3436291b399245e5e48cb14e9f | 3 | 7.25 | 0 | - |  |
| 答え待ち | hemi | 0xe42af614c125c71fc73e3ea6602d1d3622cc09f2 | 0xde42a1791243f5ea818d13830c0f2a5750631828 | 3 | 4.29 | 0 | - |  |
| 答え待ち | bsc | 0x4f9eb8b7f195b33a9250f6beac945a6031d39787 | 0x42582479c7b04f53595db44c83c4796be7e2992c | 3 | 2.65 | 1 | swap 1 | 0x39a6fdeb093a7f2373b0d0ff83a1a57caee748a4c6497ad132581efb91b6d82c |
