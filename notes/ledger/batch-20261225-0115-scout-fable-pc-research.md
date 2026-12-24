# research の単位の新しい取引 44 件を受領書で読んだ（2026-12-25 01:13 JST、scout-fable-pc）

tools/scout_batch_research.py：research の単位 132 本（結果に取引なし 80 本）、拾った取引 352 件、まだノートに無い 44 件・13 チェーン。tools/scout_batch_quickrcpt.py（公開ノード）で 43 件読めた（unichain 0x683125b3… は not_found）。依頼のファイルは読んだので消した。

結論：**新しい稼ぎ手 0**。
- ethereum 20 件：CoW の決済 8（solver）、4337 の束 9（bundler。受け取りは native で受領書に出ない＝既知の型）、0x8f5835e9… 2 件は出入り 0、0x1236c920… → 0xb1e4c92c…（0xdabcb7da、ログ 75、USDT +12.65・WETH +0.579、ガス 0.00294 ETH）は notes/earners/ethereum-0xb1e4c92c.md にある相手。
- mantle 2・metis 1（ds_scout_liq_aave_wide）：受け取りは WMNT 0.38（ガス 0.234 MNT）・端数だけ。清算の実入りではない。
- polygon 6（0x25a4b842…）：0x99a57e6c… を出して 0xeb51d9a3… を同じ枚数受け取る 1:1 の交換（包み直し）。利用者。
- linea 2・arbitrum 1・celo 1・gnosis 1：片側の両替。scroll 2：WETH 0.00005・0.000009＝端数の裁定。sonic 1：USDC 0.0008。bsc 1：WBNB 0.00029。base 4：4337 の束。

読んだままの行（先頭 10 桁の取引・送り主→宛先・関数・ガス（native）・送り主＋宛先の増減）：
```
## arbitrum 1
  0x23791494c1 0x8fcc4875->0xa51afafe 0x3593564c value=0 gas=4.52e-06 logs=3 | 0x0a1a1a10:-8.24e+20 0xaf88d065:+8.24e+08
## base 4
  0x590063effb 0x8265d9e5->0x00000000 0x765e827f value=0 gas=2.64e-06 logs=12 | 
  0x76de0cce1e 0x8265d9e5->0x00000000 0x765e827f value=0 gas=2.63e-06 logs=5 | 
  0xc94ec59b1d 0x8265d9e5->0x00000000 0x765e827f value=0 gas=3.37e-06 logs=6 | 
  0xca4b3f4e56 0x8d47ba07->0x5ff137d4 0x1fad948c value=0 gas=1.25e-06 logs=7 | 
## bsc 1
  0x5bc1ef9730 0x9999b0cd->0x9999b0cd 0xd4d6ab16 value=0 gas=0 logs=29 | 0xbb4cdb9c:+2.869e+14
## celo 1
  0x84e1fbc591 0x8e0e9992->0xce16f693 0x58181a80 value=0 gas=0.00259 logs=11 | 0x48065fbb:-1.018e+06 0xd221812d:+6.441e+14
## ethereum 20
  0x0632932143 0x49406f6d->0x9008d19f 0x13d79a0b value=0 gas=0.000122 logs=11 | 0xc02aaa39:+9.623e+12
  0x1323337e52 0x4c521367->0x9008d19f 0x13d79a0b value=0 gas=9.91e-05 logs=5 | 0xdac17f95:+3e+08 0x2260fac5:-6.119e+05
  0x170c8f3469 0x38e59dcc->0x9008d19f 0x13d79a0b value=0 gas=8.9e-05 logs=7 | 0xc02aaa39:+4.607e+16 0xdac17f95:-7.191e+07
  0x1a5d616356 0x43372efa->0x00000000 0x765e827f value=0 gas=6.21e-05 logs=7 | 
  0x323fb99550 0x92fa0bfa->0x8f5835e9 0x4a7cf362 value=0 gas=0.000364 logs=12 | 
  0x3ba3c5577c 0xa7842153->0x9008d19f 0x13d79a0b value=0 gas=0.000132 logs=13 | 0xc02aaa39:+4.471e+16
  0x5394545b57 0x03063231->0x5ff137d4 0x1fad948c value=0 gas=4.66e-05 logs=3 | 
  0x5634232273 0x43372efa->0x00000000 0x765e827f value=0 gas=0.000267 logs=18 | 
  0x5bea90891c 0x4337f306->0x4337084d 0x765e827f value=0 gas=7.02e-05 logs=6 | 
  0x6485ab8b0d 0x38e59dcc->0x9008d19f 0x13d79a0b value=0 gas=0.000316 logs=11 | 0x8236a870:+290 0xcbb7c000:+1.414e+04
  0x74b25ea616 0xa7842153->0x9008d19f 0x13d79a0b value=0 gas=0.000115 logs=8 | 0xa0b86991:+1.5e+07
  0x7cb8fb000f 0x43370e5b->0x00000000 0x765e827f value=0 gas=0.000117 logs=7 | 
  0x7e7250104a 0x7b5cb95e->0x5ff137d4 0x1fad948c value=0 gas=4.79e-05 logs=3 | 
  0x9cb7b837f5 0x433790f3->0x00000000 0x765e827f value=0 gas=0.000201 logs=11 | 
  0xa1090ed7a4 0x7f078b62->0x4337084d 0x765e827f value=0 gas=0.00013 logs=12 | 
  0xbe3c34fbd0 0x1236c920->0xb1e4c92c 0xdabcb7da value=0 gas=0.00294 logs=75 | 0xdac17f95:+1.265e+07 0xc02aaa39:+5.791e+17
  0xd4cac77c1c 0x4c521367->0x9008d19f 0x13d79a0b value=0 gas=0.000245 logs=19 | 0xc02aaa39:+1.497e+14
  0xe234683921 0x49406f6d->0x9008d19f 0x13d79a0b value=0 gas=0.000134 logs=13 | 
  0xf49809ad08 0x8f47a238->0x00000000 0x765e827f value=0 gas=4.13e-05 logs=3 | 
  0xf5c488c8b0 0x84b3ccc2->0x8f5835e9 0x4a7cf362 value=0 gas=0.000345 logs=10 | 
## gnosis 2
  0xe36b62e446 0x000d114a->0x1afe4be1 0x680896ed value=0 gas=9.28e-05 logs=26 | 0x9c58bacc:-7.276e+17 0x17712762:+4.578e+20
  0xfd65a93c25 0x07bf3459->0x6c69c1e8 0x567b36d7 value=0 gas=0.00116 logs=271 | 0x0ca4f555:+2e+16 0xf3220cd8:+12 0xddafbb50:+1090 0xe91d153e:+2.695e+16
## linea 2
  0x3a8ca6cf61 0xffffc97b->0x8be024b5 0xa026383e value=0 gas=7.39e-06 logs=3 | 0x17621186:+8.632e+07 0xe5d7c2a4:-5.5e+16
  0x59674afab4 0xffffc97b->0x80e38291 0x2cc4081e value=0 gas=9.92e-06 logs=5 | 0xe5d7c2a4:-7.4e+16 0x17621186:+1.162e+08
## mantle 2
  0xc0e0901b6c 0xdf4eeb1d->0x9208b0db 0x3948af85 value=0 gas=0.234 logs=71 | 0x78c1b0c9:+3.836e+17 0xcabae6f6:+5 0xcda86a27:+1.046e+13
  0xcc319d56c8 0xefd516e9->0x0cc26940 0x817a50bf value=0 gas=0.123 logs=45 | 0xcabae6f6:+73
## metis 1
  0x87b7c511d1 0xfdb241b4->0xf2ab0bd9 0xf59a766f value=0 gas=0.02 logs=31 | 0xbb06dca3:+94 0xea32a966:+15
## polygon 6
  0x058bd4fb57 0x4d9b9601->0x25a4b842 0xd9f0f7f5 value=0 gas=0.0964 logs=8 | 0xeb51d9a3:+4.173e+08 0x99a57e6c:-4.173e+08
  0x17f039e605 0x6477a8c8->0x25a4b842 0xd286f3cf value=0 gas=0.0596 logs=8 | 0xeb51d9a3:+1.237e+09 0x99a57e6c:-1.237e+09
  0x76737c323d 0x6477a8c8->0x25a4b842 0xd9f0f7f5 value=0 gas=0.0628 logs=8 | 
  0xeee7718166 0x4d9b9601->0x25a4b842 0xd286f3cf value=0 gas=0.0895 logs=8 | 0xeb51d9a3:+4.617e+07 0x99a57e6c:-4.617e+07
  0xfbe2f28cfb 0x4d9b9601->0x25a4b842 0xd286f3cf value=0 gas=0.09 logs=8 | 0xeb51d9a3:+9.174e+06 0x99a57e6c:-9.174e+06
  0xfdd91ac055 0x6477a8c8->0x25a4b842 0xd9f0f7f5 value=0 gas=0.0668 logs=8 | 0xeb51d9a3:+5.442e+09 0x99a57e6c:-5.442e+09
## scroll 2
  0x2108fccc2b 0xaccb588d->0x6c03890d 0x01000000 value=0 gas=3.39e-06 logs=19 | 0x53000000:+5.493e+13
  0xcd02c0394f 0xaccb588d->0x6c03890d 0x01000000 value=0 gas=3.28e-06 logs=11 | 0x53000000:+8.517e+12
## sonic 1
  0x47bb544798 0xca585e09->0xc911aa87 0x26887f26 value=3e-18 gas=0.0219 logs=10 | 0x29219dd4:+799
## unichain 1
  読めない {'tx': '0x683125b3a02a468a7dc686dc11df5dc3633ff425c317b0aa9cba85b7d02c269a', 'error': 'not_found'}
```

## 追記（01:17）：0xbe3c34fb…（ethereum、ブロック 26,701,074）の中身
受領書の出入りを全部読んだ：Aave v3（Ethereum 本体）の清算。借り手 0x54a6c26d… の借金 USDT 12,910 を返し（変動の借金トークン 0x6df1c1e3… が同じ枚数消える）、aWETH 8.587 が消えて WETH 8.505 が清算者へ（0.082 は Aave の金庫 0x464c71f6…）。WETH 8.248 → cbBTC → WBTC → crvUSD → USDT 13,430 で返し、残り USDT 510 で WETH 0.322 を買い戻す。契約 0xb1e4c92c… に残ったのは **WETH 0.579（ほどいて ETH）＋USDT 12.65**、ガス 0.00294 ETH。ブロックの作り手への払いは受領書では見えない（未確認）。
判定：Yearn の競売も取っている既知の速い相手（earners/ethereum-0xb1e4c92c）。Aave v3 Ethereum の清算は同じブロックの取り合い＝新しい候補ではない。
