# research の単位の新しい取引（2 回目、2026-12-25 01:38 JST、scout-fable-pc）

tools/scout_batch_research.py --who scout-fable-pc：research の単位 132 本（結果に取引なし 81 本）、拾った取引 362 件。依頼のファイルに無いもの 61 件を公開ノードで読んだ（60 件読めた。unichain 0x683125b3… は 2 回目も not_found）。
**61 件のうち 16 件は 01:13 に読んだものの読み直しだった**（公開ノードで読むと依頼のファイルを消すので、次の回も「新しい」に戻っていた）。道具を直した：research の仕分けのノートに出ている取引は済みに数える（前：61 件 → 後：45 件。このノートを置いた後は下の確かめの数）。

本当に新しい 45 件の結論：**新しい稼ぎ手 0**。
- polygon 19（0x8ca97f41…・0x6652d0f0…）：0x99a57e6c… を出して 0xeb51d9a3… を同じ枚数受け取る 1:1 の包み直し（利用者）。0x6652d0f0… あての 4 件は片側の受け取り。0xeb1bc98b… 1 件は USDT 1.88 の支払い。
- ethereum 8：CoW の決済（solver。受け取りは USDT 220・WETH 0.0055 など決済の端数）。
- scroll 6：0xfd541d0e… あて 3 件は native を払って端数を受け取る利用者、0x3f2ebb1a… あて 2 件（ログ 83・89）は WETH 0.000001〜0.000003＝端数の裁定。
- sonic 3（0x5541b7d1… → 0x67803fe6…）：USDC 30 を払い 0x039e2fb6…（wS）1,159〜1,165 枚を受け取る買い。
- celo 2・linea 2・optimism 1・bsc 2・base 1・mantle 1（ログ 147・出入り 0）・gnosis 1：片側の両替・作り手の束の中の裁定（WBNB 0.00008〜0.00029）・端数。

読んだままの行（取引の先頭 12 文字・送り主→宛先・関数・ガス（native）・送り主＋宛先の増減）：
```
## base 5
  0x3d39f561c0 0x464161de->0x1acd9023 0x75df3dc5 value=0 gas=3.73e-06 logs=20 | 0x42000000:+6.761e+12
  0x590063effb 0x8265d9e5->0x00000000 0x765e827f value=0 gas=2.64e-06 logs=12 | 
  0x76de0cce1e 0x8265d9e5->0x00000000 0x765e827f value=0 gas=2.63e-06 logs=5 | 
  0xc94ec59b1d 0x8265d9e5->0x00000000 0x765e827f value=0 gas=3.37e-06 logs=6 | 
  0xca4b3f4e56 0x8d47ba07->0x5ff137d4 0x1fad948c value=0 gas=1.25e-06 logs=7 | 
## bsc 3
  0x20ab781a7e 0x9999b0cd->0x9999b0cd 0xd4d6ab16 value=0 gas=0 logs=50 | 0xbb4cdb9c:+1.644e+14
  0x547ce82126 0x9999b0cd->0x9999b0cd 0xd4d6ab16 value=0 gas=0 logs=41 | 0xbb4cdb9c:+8.025e+13
  0x5bc1ef9730 0x9999b0cd->0x9999b0cd 0xd4d6ab16 value=0 gas=0 logs=29 | 0xbb4cdb9c:+2.869e+14
## celo 2
  0x0a8fd6f5e9 0x94dcd374->0xa6f99933 0x0a6b2d46 value=0 gas=0.0982 logs=4 | 0x48065fbb:+8.098e+06 0xd221812d:-5.116e+15
  0xcc2d7d2d0e 0x94dcd374->0xa6f99933 0x086b2d45 value=0 gas=0.0925 logs=4 | 0x471ece37:+6.675e+20 0x48065fbb:-3.507e+07
## ethereum 17
  0x1a5d616356 0x43372efa->0x00000000 0x765e827f value=0 gas=6.21e-05 logs=7 | 
  0x1b3af1ca06 0x4c521367->0x9008d19f 0x13d79a0b value=0 gas=0.000175 logs=8 | 0xdac17f95:+2.2e+08 0xa0b86991:+4e+06
  0x5394545b57 0x03063231->0x5ff137d4 0x1fad948c value=0 gas=4.66e-05 logs=3 | 
  0x5634232273 0x43372efa->0x00000000 0x765e827f value=0 gas=0.000267 logs=18 | 
  0x5a13a34ec8 0x49406f6d->0x9008d19f 0x13d79a0b value=0 gas=0.000215 logs=18 | 0x6b175474:+5.134e+12
  0x5bea90891c 0x4337f306->0x4337084d 0x765e827f value=0 gas=7.02e-05 logs=6 | 
  0x7cb8fb000f 0x43370e5b->0x00000000 0x765e827f value=0 gas=0.000117 logs=7 | 
  0x7e7250104a 0x7b5cb95e->0x5ff137d4 0x1fad948c value=0 gas=4.79e-05 logs=3 | 
  0x9cb7b837f5 0x433790f3->0x00000000 0x765e827f value=0 gas=0.000201 logs=11 | 
  0xa1090ed7a4 0x7f078b62->0x4337084d 0x765e827f value=0 gas=0.00013 logs=12 | 
  0xa1914030ad 0x4c521367->0x9008d19f 0x13d79a0b value=0 gas=0.000109 logs=6 | 0x51491077:+5.979e+18
  0xa2d9a1bd58 0xa7842153->0x9008d19f 0x13d79a0b value=0 gas=0.00037 logs=24 | 0xdac17f95:-1.617e+06
  0xb30b844c2c 0x38e59dcc->0x9008d19f 0x13d79a0b value=0 gas=9.1e-05 logs=6 | 0xa0b86991:+1e+06
  0xb4e1b8b1e7 0x38e59dcc->0x9008d19f 0x13d79a0b value=0 gas=0.000107 logs=7 | 0xc02aaa39:+5.543e+15 0xdac17f95:-8.58e+06
  0xc197673a9e 0xa7842153->0x9008d19f 0x13d79a0b value=0 gas=0.000389 logs=20 | 0xa0b86991:+2.305e+05
  0xe265c1821c 0x49406f6d->0x9008d19f 0x13d79a0b value=0 gas=0.000285 logs=13 | 0xdac17f95:+4387
  0xf49809ad08 0x8f47a238->0x00000000 0x765e827f value=0 gas=4.13e-05 logs=3 | 
## gnosis 1
  0xfd65a93c25 0x07bf3459->0x6c69c1e8 0x567b36d7 value=0 gas=0.00116 logs=271 | 0x0ca4f555:+2e+16 0xf3220cd8:+12 0xddafbb50:+1090 0xe91d153e:+2.695e+16
## linea 2
  0x5a55ab9a40 0xffffc97b->0x8be024b5 0xa026383e value=0 gas=2.45e-05 logs=3 | 0x17621186:+8.697e+07 0xe5d7c2a4:-5.5e+16
  0xccaebbd135 0xffffc97b->0x80e38291 0x2cc4081e value=0 gas=2.07e-05 logs=5 | 0xe5d7c2a4:-7.4e+16 0x17621186:+1.17e+08
## mantle 1
  0x78267f00b2 0x4dde0002->0x4783a040 0x06895412 value=0 gas=0.235 logs=147 | 
## optimism 1
  0x05b6b72d44 0xf621c9e6->0x9ee35bf1 0xa026383e value=0 gas=5.17e-08 logs=3 | 0x1f32b1c2:+1.63e+15 0x0b2c639c:-3.227e+06
## polygon 19
  0x01d5a7889f 0x1311fa82->0x8ca97f41 0xd286f3cf value=0 gas=0.0571 logs=8 | 0xeb51d9a3:+2.024e+10 0x99a57e6c:-2.024e+10
  0x11e9673211 0x1311fa82->0x8ca97f41 0xd286f3cf value=0 gas=0.0571 logs=8 | 0xeb51d9a3:+5.364e+09 0x99a57e6c:-5.364e+09
  0x2cd7a2eb1c 0xc761199d->0x6652d0f0 0xd9f0f7f5 value=0 gas=0.156 logs=9 | 0xeb51d9a3:+1.568e+10
  0x325e151ad6 0x0e3b3699->0x8ca97f41 0xd286f3cf value=0 gas=0.0667 logs=8 | 0xeb51d9a3:+5.022e+08 0x99a57e6c:-5.022e+08
  0x4511270aab 0x81c196fc->0x8ca97f41 0xd9f0f7f5 value=0 gas=0.0623 logs=8 | 0x99a57e6c:-5.133e+10 0xeb51d9a3:+5.133e+10
  0x76d0b2e3b0 0x70f249e0->0x6652d0f0 0xd9f0f7f5 value=0 gas=0.105 logs=9 | 0xeb51d9a3:+2.372e+11
  0x79bae00841 0xc65f99b8->0xeb1bc98b 0xa13478f5 value=0 gas=0.22 logs=35 | 0xc2132d05:-1.883e+06
  0x8206419dbe 0x0e3b3699->0x8ca97f41 0xd9f0f7f5 value=0 gas=0.0734 logs=8 | 0xeb51d9a3:+3.588e+08 0x99a57e6c:-3.588e+08
  0x83a5c1365c 0x81c196fc->0x8ca97f41 0xd286f3cf value=0 gas=0.0526 logs=8 | 0x99a57e6c:-4.663e+09 0xeb51d9a3:+4.663e+09
  0x8c1afde895 0x1f93c59d->0x8ca97f41 0xd9f0f7f5 value=0 gas=0.108 logs=8 | 0xeb51d9a3:+1.455e+09 0x99a57e6c:-1.455e+09
  0x8feaf3e444 0xfd14652a->0x8ca97f41 0xd9f0f7f5 value=0 gas=0.0733 logs=8 | 0x99a57e6c:-9.024e+08 0xeb51d9a3:+9.024e+08
  0x90c893cbee 0x6b316d70->0x8ca97f41 0xd286f3cf value=0 gas=0.0609 logs=8 | 0x99a57e6c:-2.926e+09 0xeb51d9a3:+2.926e+09
  0xa739912308 0x6b316d70->0x8ca97f41 0xd9f0f7f5 value=0 gas=0.0721 logs=8 | 0x99a57e6c:-2.033e+10 0xeb51d9a3:+2.033e+10
  0xbe427e9cf4 0xc761199d->0x6652d0f0 0xd9f0f7f5 value=0 gas=0.165 logs=9 | 0xeb51d9a3:+1.425e+11
  0xccf2219294 0x1f93c59d->0x8ca97f41 0xd9f0f7f5 value=0 gas=0.117 logs=8 | 0xeb51d9a3:+1.988e+09 0x99a57e6c:-1.988e+09
  0xd1e704cc45 0x70f249e0->0x6652d0f0 0xd9f0f7f5 value=0 gas=0.105 logs=9 | 0xeb51d9a3:+6.091e+11
  0xd5d903e99e 0x1311fa82->0x8ca97f41 0xd286f3cf value=0 gas=0.0571 logs=8 | 0xeb51d9a3:+6.839e+09 0x99a57e6c:-6.839e+09
  0xef7ffc024d 0xfd14652a->0x8ca97f41 0xd286f3cf value=0 gas=0.0667 logs=8 | 0x99a57e6c:-1.734e+08 0xeb51d9a3:+1.734e+08
  0xf020838d32 0x1f93c59d->0x8ca97f41 0xd286f3cf value=0 gas=0.0899 logs=8 | 0xeb51d9a3:+1.564e+08 0x99a57e6c:-1.564e+08
## scroll 6
  0x6b662c0e72 0x7b0cf984->0xfd541d0e 0xd7570e45 value=0.001492 gas=6.13e-06 logs=3 | 0x3c1bca5a:+4753
  0x6cd8a52eea 0x8f314cf5->0x3f2ebb1a 0x680c0fb7 value=0 gas=1.81e-06 logs=83 | 0x53000000:+9.557e+11 0x06efdbff:+4340 0xf55bec9c:+2118
  0xa0fcfedd41 0x7b0cf984->0xfd541d0e 0xd7570e45 value=0.00122 gas=6.01e-06 logs=3 | 0x06efdbff:+1.931e+06
  0xcb1546e713 0x8f314cf5->0x80e38291 0x2cc4081e value=0 gas=2.92e-06 logs=3 | 0x06efdbff:-5.443e+04
  0xd532f6a57b 0x8f314cf5->0x3f2ebb1a 0x6ed329d5 value=0 gas=1.9e-06 logs=89 | 0x53000000:+2.66e+12 0xf55bec9c:+818
  0xde8fa8cb7a 0x7b0cf984->0xfd541d0e 0xd7570e45 value=0 gas=4.66e-06 logs=13 | 0x06efdbff:-2.333e+06 0x3c1bca5a:+9398 0xf55bec9c:-2.333e+06
## sonic 3
  0x23402866d8 0x5541b7d1->0x67803fe6 0x2a443fae value=0 gas=0.0374 logs=12 | 0x29219dd4:-2.995e+07 0x039e2fb6:+1.159e+21
  0x2d91e5c29d 0x5541b7d1->0x67803fe6 0x2a443fae value=0 gas=0.0289 logs=7 | 0x29219dd4:-3e+07 0x039e2fb6:+1.161e+21
  0xf248ecdc1f 0x5541b7d1->0x67803fe6 0x2a443fae value=0 gas=0.0366 logs=11 | 0x29219dd4:-3.01e+07 0x039e2fb6:+1.165e+21
## unichain 1
  読めない {'tx': '0x683125b3a02a468a7dc686dc11df5dc3633ff425c317b0aa9cba85b7d02c269a', 'error': 'not_found'}
```
