# research の単位と流し見の候補の受領書（2026-12-25 02:05 JST、scout-fable-pc）

- research の単位 132 本（結果に取引なし 80 本）、拾った取引 355 件、うち新しい 21 件（bsc 6・gnosis 2・ink 3・optimism 1・sonic 9）。流し見の深掘り候補 2 組（hyperevm 0x86eac686…→0xa5aaed97…、polygon 0x828a2863…）の 6 件も一緒に、公開ノードで受領書を読んだ（tools/scout_batch_quickrcpt.py、27 件とも読めた）。
- 結果：**稼ぎ手 0**。hyperevm は 1 つのトークンを約 820 枚払って別のトークンを受け取る片側の両替（5 回とも同じ向き）、polygon は 0x1bdf71ed… と USDT の行き来（自分の口座での売り買い）。sonic の 9 件は wS と USDC の片側の両替（買いと売りが別の取引）。bsc 0xe571759d…→0x0ed943ce…（+0.11 WBNB・+0.0023 WBNB）は台帳にある薄いプールの逆張り（notes/earners/bsc-0xe571759d.md、同じブロックの取り合い）。gnosis・optimism の 3 件は送り主の受け取り 0。
- 判定：全部「まねない」（片側の売り買い＝元手が要る、または既知の速い相手）。

```
## hyperevm 3
  0x19a97d0a2e 0x86eac686->0xa5aaed97 0xcdea487c value=0 gas=1.91e-05 logs=3 | 0x5e105266:-8.207e+20 0x9065e315:+8.938e+08
  0xcf6db18ee2 0x86eac686->0xa5aaed97 0xcdea487c value=0 gas=2.24e-05 logs=3 | 0x5e105266:-8.123e+20 0x9065e315:+8.847e+08
  0x030ad95fa8 0x86eac686->0xa5aaed97 0xcdea487c value=0 gas=1.91e-05 logs=3 | 0x5e105266:-7.784e+20 0x9065e315:+8.478e+08
## polygon 3
  0xb2e610606d 0x828a2863->0x828a2863 0x34fcd5be value=0 gas=0.166 logs=8 | 0x1bdf71ed:-1e+21 0xc2132d05:+1.332e+08
  0xfcf836f0f9 0x828a2863->0x828a2863 0x34fcd5be value=0 gas=0.177 logs=11 | 0xc2132d05:-1.253e+08 0x1bdf71ed:+1.032e+21
  0xce876d9400 0x828a2863->0x828a2863 0x34fcd5be value=0 gas=0.166 logs=8 | 0x1bdf71ed:-5.058e+20 0xc2132d05:+6.734e+07
## bsc 6
  0x196f014e10 0xc49daa38->0x10ed43c7 0x18cbafe5 value=0 gas=5.55e-06 logs=5 | 0x6a8c6d38:-2.98e+24 0xbb4cdb9c:+7.145e+17
  0x206b9aedbf 0xe571759d->0x0ed943ce 0x1052f631 value=0 gas=3.03e-05 logs=45 | 0xbb4cdb9c:+1.117e+17
  0x9110976145 0x39fc9fbf->0x10ed43c7 0x5c11d795 value=0 gas=7.87e-06 logs=5 | 0xcae117ca:-1e+20 0x55d39832:+6.202e+20
  0xca1b585d13 0xdaeb23db->0xe2817a44 0x value=0.03 gas=9.99e-05 logs=38 | 0xe2817a44:+2.506e+19 0xcc7a0dbe:+1.626e+18
  0xd423796328 0x5d4fec2d->0x5994814f 0x0c307f76 value=0.202 gas=2.75e-05 logs=13 | 0xbb4cdb9c:-2.01e+17 0x792a8226:+1.816e+23
  0xfdce0b4d76 0xe571759d->0x0ed943ce 0x1052f631 value=0 gas=2.91e-05 logs=42 | 0xbb4cdb9c:+2.293e+15
## gnosis 2
  0xcfafb8a120 0x9844017c->0x3f44f0fc 0x0102fa44 value=0 gas=1.67e-06 logs=8 | 
  0xdf17d46b83 0x9844017c->0x3f44f0fc 0x0102fa45 value=0 gas=0.000329 logs=8 | 
## ink 3
  0x729a3159d6 0x427873d8->0x00000000 0x2894adf9 value=0 gas=6.06e-06 logs=8 | 0xe3431676:-1.499e+08 0xabec6aea:+9.384e+17
  0x9b73304ea1 0x427873d8->0x00000000 0x2894adf9 value=0 gas=6.3e-06 logs=8 | 0xe3431676:-1.917e+08 0x30987adf:+2.901e+18
  0xccfb39fa6e 0xe020f089->0x8f98a825 0x0c307f76 value=0 gas=6.12e-06 logs=10 | 0xe7e553cd:-1.733e+17 0x0200c290:+1.295e+08
## optimism 1
  0x78607abb04 0xe492c95b->0x81d40f21 0x57ecfd28 value=0 gas=1.82e-07 logs=4 | 
## sonic 9
  0x06474e115d 0x0c56d614->0xe4ba0871 0xf59a7099 value=0 gas=0.011 logs=3 | 0x29219dd4:+1.19e+07 0x039e2fb6:-4.615e+20
  0x0a10676684 0x0c56d614->0xe4ba0871 0xc67fe489 value=0 gas=0.0116 logs=3 | 0x039e2fb6:+3.75e+20 0x29219dd4:-9.621e+06
  0x29d5d9817c 0x86de987c->0x9282a6c6 0x414bf389 value=0 gas=0.00883 logs=3 | 0x29219dd4:+1.516e+06 0x039e2fb6:-5.882e+19
  0x33a5f3c4bb 0x86de987c->0x9282a6c6 0xdb3e2198 value=0 gas=0.00904 logs=3 | 0x039e2fb6:+5.882e+19 0x29219dd4:-1.523e+06
  0x5befdecdfe 0x0c56d614->0xe4ba0871 0xc67fe489 value=0 gas=0.0116 logs=3 | 0x039e2fb6:+3.75e+20 0x29219dd4:-9.617e+06
  0x65f818fe91 0x86de987c->0x9282a6c6 0x414bf389 value=0 gas=0.00848 logs=3 | 0x29219dd4:+1.516e+06 0x039e2fb6:-5.882e+19
  0xae4b55be96 0x0c56d614->0xe4ba0871 0xc67fe489 value=0 gas=0.0116 logs=3 | 0x039e2fb6:+1.615e+20 0x29219dd4:-4.179e+06
  0xb95d157187 0x0c56d614->0xe4ba0871 0xc67fe489 value=0 gas=0.0115 logs=3 | 0x039e2fb6:+3e+20 0x29219dd4:-7.759e+06
  0xd22832b1e4 0x86de987c->0x9282a6c6 0xdb3e2198 value=0 gas=0.00939 logs=3 | 0x039e2fb6:+5.882e+19 0x29219dd4:-1.523e+06
```
