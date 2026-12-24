# tx_skim の earners と event_ledger の top で台帳に無い送り主（20261224-1830・scout-pc）

出典：wiki status/tx_skim.json（2026-12-24 17:38 JST）・status/event_ledger.json（2026-12-24 18:16 JST）。額と回数はサーバーの流し見の値（読んだ数字・**未確認**）。RPC は呼んでいない。

| 判定 | チェーン | 送り主 | 呼び出し先 | 種類・回数 | 差し引き | 証拠の取引 |
|---|---|---|---|---|---|---|
| まねない（公開の入口の利用者・同じ呼び出し先の送り主 25 人） | bsc | 0x5a951824d577573a79de803810d7581e4f4b1bb1 | 0xbc35a4148795c2b735a39669ec352698f69d17f1 | 流し見 7 日 324 回／1017 取引 | 推定 +1147 ドル | 0xfedee502794b984eb4635e8482e8d12641b91ef4656d218bc371b7a3bdd45c9d |
| まねない（公開の入口の利用者・同じ呼び出し先の送り主 8 人） | bsc | 0x6cea00a129a39f5e7ed05e8529f64b45a488ad14 | 0x5ce1ed72bd68f6cb1d679a6927fc3d0180647e75 | 流し見 7 日 433 回／874 取引 | 推定 +509 ドル | 0xffcacfcf3af3a71c2700a86fa2c54552c8214e64a5e6f6396809286e597e5e98 |
| 保留（受領書の答え待ち） | arbitrum | 0xee79e2c9efb228ae07035feedd432987b04b2e7d |  | liquidation（aave）契約 0x3ff516b8 の送り主・見本 5 回／契約の 7 日 7 件・送り主 3 人 | — | 0x6182886f91f7923290c9572b4c2cec028658ffe0feed3b0f5558967a70583e96 |
| 保留（受領書の答え待ち） | base | 0x0d35bdf9faa813ffe91bd6ca5b3d905b422a282b | 0x737eebe9a5324eb29ba9fb6883f4fe857f7eaa66 | liquidation（euler_v2）契約 0x859160db の送り主・見本 2 回／契約の 7 日 1 件・送り主 4 人 | — | 0x61ee4f1067b70a7f5966478366653688994b3a5b847fbe943eefc5913cb66180 |
| 保留（受領書の答え待ち） | berachain | 0x09cffa2b8bd2e03238b923eff84903366c31ba25 | 0xe301e48f77963d3f7dbd2a4796962bd7f3867fb4 | 流し見 7 日 449 回／875 取引 | 推定 +21 ドル | 0xfe9355dd2b808400c3e1ee9658caf97e46ae4e02ee54070103e110943b454afd |
| 保留（受領書の答え待ち） | bsc | 0x227e8b41a65eecd16f6376862214357ee5cc700b | 0x5994814f2c4040b863a0125a45de152a8c2a4dec | 流し見 7 日 990 回／2438 取引 | 推定 +5784 ドル | 0xffb18d92b904d96afa440560adee1ec14f04dfcb11a6790516fe93fe3c1d711c |
| 保留（受領書の答え待ち） | cro | 0xf40c12522d566edce202040fd204d8a2f89322f5 | 0x3417ef71a5a995de52ae911cb3d75d2ecce47add | liquidation（compound_v2）契約 0xd1915330 の送り主・見本 2 回／契約の 7 日 18 件・送り主 11 人 | — | 0xe45cf64d13a39ba591cef3b2637fc90873b1f58ebbf104e63f6808c8157dfb1a |
| 保留（受領書の答え待ち） | cro | 0xbc2bb206e530974b6ac4a44253aa74d5add5ea53 | 0x3417ef71a5a995de52ae911cb3d75d2ecce47add | liquidation（compound_v2）契約 0x65dbb59a の送り主・見本 1 回／契約の 7 日 2 件・送り主 3 人 | — | 0xaecd901f215c61c65448f2bb9868465d49c4ca34ce261f5f213eade94cf6b05e |
| 保留（受領書の答え待ち） | cro | 0x9af1ff3700ac1a6ef57056c6fbe03041f886cfb0 | 0x3417ef71a5a995de52ae911cb3d75d2ecce47add | liquidation（compound_v2）契約 0x65dbb59a の送り主・見本 1 回／契約の 7 日 2 件・送り主 3 人 | — | 0x9c12e95ce0bab093d7909ec01a822fdfe284a588c8a5fe3f6c7790b23c17c268 |
| 保留（受領書の答え待ち） | cro | 0x1f688725d1199b3af9962045a32a3d99a67ecf08 | 0x3417ef71a5a995de52ae911cb3d75d2ecce47add | liquidation（compound_v2）契約 0x65dbb59a の送り主・見本 1 回／契約の 7 日 2 件・送り主 3 人 | — | 0xca68d30e05b11170b248ccf2db6ef9f1c1c0208fbb23d4c212fb583a9ab0722b |
| 保留（受領書の答え待ち） | ethereum | 0x10629a41f0de953b2a71a8fabbbfcee90410039d | 0x0c9a3dd6b8f28529d72d7f9ce918d493519ee383 | liquidation（euler_v2）契約 0x45c3b59d の送り主・見本 1 回／契約の 7 日 1 件・送り主 2 人 | — | 0x04b5094d82ae2b73b004d4244fe7a0df961cac9c6ae3fe4ac01de7004a066985 |
| 保留（受領書の答え待ち） | ethereum | 0xb2e299aacb9ca9391d2855e70c6a3e131a5f06a6 | 0x2064775798c90d3aa9fadbe3f50eb57b4ff506c2 | liquidation（morpho_pre）契約 0x860ce7e3 の送り主・見本 2 回／契約の 7 日 2 件・送り主 1 人 | — | 0xd77c6e5a86985e89ff2a7a0c81bf19e2d3f4d62e0aea90a100bfb5f8aab71dd1 |
| 保留（受領書の答え待ち） | ethereum | 0xd7754cd2e86372587993584913d1a75aea770716 | 0x3e8282bd1bfabd23249701e978e9db3df3d7073a | 流し見 7 日 495 回／1470 取引 | 推定 +14681 ドル | 0xff35ade4f1fedc129ee87a862bf9892dc7f22105839a9d9207802eac2d2f4938 |
| 保留（受領書の答え待ち） | flr | 0xbfea9a3f8ff7d677ceae3871fdc8e7d74eadcf6c | 0x20ba2ca099a89597c3332a4442eca2978605ca95 | liquidation（morpho_blue）契約 0xf4346f51 の送り主・見本 2 回／契約の 7 日 4 件・送り主 12 人 | — | 0xebc888d18e42950b1cc20e26dd1c2b28e030c484b482ff3f866e39814095c2fa |
| 保留（受領書の答え待ち） | flr | 0xfed2630c266943de9967602e68a0de36000a7824 | 0xca11bde05977b3631167028862be2a173976ca11 | liquidation（morpho_blue）契約 0xf4346f51 の送り主・見本 3 回／契約の 7 日 4 件・送り主 12 人 | — | 0x9afdaf1cdb0fd216cc518246fc6279da3b84e2f97ba4dffaa82817aca3436242 |
| 保留（受領書の答え待ち） | hyperevm | 0x9cae352d5f99c9f3043e28f2fd9722af1147f9f2 | 0xd7a31895701fdcd720c5ee9576548367afd4d212 | liquidation（fraxlend）契約 0x06fd9d03 の送り主・見本 2 回／契約の 7 日 2 件・送り主 4 人 | — | 0xcfb82232cbb691e74a8a6ddaa19a29d63551c9815ee4244aacb1c18c16c2f66a |
| 保留（受領書の答え待ち） | hyperliquid | 0x843989f9f6979cd2ee7625c643b06740b628446b | 0x7def8baa282818339edfffc28c450fd494499819 | liquidation（euler_v2）契約 0x94f5c76a の送り主・見本 1 回／契約の 7 日 1 件・送り主 3 人 | — | 0xe6457d170920da8aec0844c3ee5fc6b7641013b76f4a866273c9c2af5c765693 |
| 保留（受領書の答え待ち） | hyperliquid | 0x9cae352d5f99c9f3043e28f2fd9722af1147f9f2 | 0xd7a31895701fdcd720c5ee9576548367afd4d212 | liquidation（fraxlend）契約 0x06fd9d03 の送り主・見本 1 回／契約の 7 日 2 件・送り主 3 人 | — | 0x6d6d696e16b03635c9299bc59d3a072f16610af2c603560716fdfc6f21fad0b6 |
| 保留（受領書の答え待ち） | pls | 0x7c172806cb104c6c47324ab64c0bb55505b838d6 | 0x0643da6633b2dcaefcb99dcf0342426718f9123c | redemption（liquity_v1_redemption）契約 0x248262ea の送り主・見本 3 回／契約の 7 日 19 件・送り主 8 人 | — | 0xbee51b9343266e7635ee1eca87a4676601f933cb574bd502ad593f12b877298b |
| 保留（受領書の答え待ち） | pls | 0x174fefd9bfc2b5d3fd6fe403d93c92d2297608dd | 0x2e5dd44df0517af1a5da29e565b5f822f3685b51 | redemption（liquity_v1_redemption）契約 0xc2d07207 の送り主・見本 1 回／契約の 7 日 29 件・送り主 3 人 | — | 0x9e8eec5d818d2618a8019454b8a1eb5492bed5afe2fa286c23de4039606c6c7d |
| 保留（受領書の答え待ち） | pls | 0x174fefd9bfc2b5d3fd6fe403d93c92d2297608dd | 0x520e5c83670cf9ad690709abac300370539d8ed3 | redemption（liquity_v1_redemption）契約 0x248262ea の送り主・見本 3 回／契約の 7 日 19 件・送り主 8 人 | — | 0xc4991154e3fbdb33a04b44e829ef61e75393250a4b8cc23546e660a551d3b75a |
| 保留（受領書の答え待ち） | pls | 0xd9ec534d1850a96d6bb8cf42a374bdf683b10fd5 | 0xf4c7389afcf4601b74462a79e6022c6bd998e938 | redemption（liquity_v1_redemption）契約 0x248262ea の送り主・見本 2 回／契約の 7 日 19 件・送り主 8 人 | — | 0xd2701a68a77648be39bb519af2ef2b636db7435d8371f3968ff94b5905c036f3 |
| 保留（受領書の答え待ち） | robinhood | 0x6866a6a28129839f67da069ceb68ad258830363e | 0xf9bf69282d7c1918bc41148d4fb37c2469b2fa1c | harvest（yearn_v2_harvest）契約 0xf9bf6928 の送り主・見本 1 回／契約の 7 日 2 件・送り主 2 人 | — | 0xb81dc184869d038c58fd8e8ea6f6609f9fd8ca3ed537d7dd98518ddd8a0b6994 |
| 保留（受領書の答え待ち） | scroll | 0x6d4aa2584ff762d80cf9fdc145e427115c35d8e3 | 0x5c6814fcfa4e8e836b747ddabb9c7ac258968038 | liquidation（aave）契約 0x4ce1a1ec の送り主・見本 4 回／契約の 7 日 1 件・送り主 3 人 | — | 0x7ec438ccdc3602d13bf753e93e2a5b21132808c65fa93d430206b8b0bf10b36f |
| 保留（受領書の答え待ち） | sonic | 0x824bcaae77decf2cf2216332918355000352495c | 0xc31e93787fcd5702bc7f22f4231a400eed3d30ef | liquidation（aave）契約 0xedc3cfb1 の送り主・見本 2 回／契約の 7 日 3 件・送り主 5 人 | — | 0xd8376d778eaf0fea3966a672172aee87cceafb781c345a389b84522d24b34759 |
| 保留（受領書の答え待ち） | unichain | 0x57ba1e40ef840635e76e8360e89305000b22061b | 0x54c7b55f0226b58cb4a35c9471c4b414d0b0e082 | liquidation（compound_v2）契約 0x53bc8740 の送り主・見本 3 回／契約の 7 日 2 件・送り主 3 人 | — | 0xfd7d253136edf3b308b449e8b7181dd0e7732eaa1eec4e6d6f6013e98c5bf010 |
| 保留（受領書の答え待ち） | unichain | 0x492539f404db7aaa985546e1f48bbb3d4a447b04 | 0x6cef9a1c1ebe92f7b809104f574973dd05ce23d5 | liquidation（euler_v2）契約 0x218c9e96 の送り主・見本 1 回／契約の 7 日 1 件・送り主 1 人 | — | 0xb7cf9b27018200864603b303b06a26845b07e2259205874231be8efac7bf0d5b |

## 証拠の取引 12 件のうち 10 件を受領書で読んだ（scout-fable-pc、tools/rpc_quick.py、2026-12-24 18:38 JST。表の見出しの「scout-pc」は道具の既定の名前で、この表は scout-fable-pc が作った。依頼は出していない）
| チェーン | 送り主 → 呼び出し先 | 取引 | 送り主＋呼び出し先の差し引き | ガス | 判定 |
|---|---|---|---|---|---|
| hyperevm | 0x9cae352d5f99c9f3043e28f2fd9722af1147f9f2 → 0xd7a31895701fdcd720c5ee9576548367afd4d212（0x7583aac7） | 0xcfb82232cbb691e74a8a6ddaa19a29d63551c9815ee4244aacb1c18c16c2f66a（ブロック 49915328、2026-10-30 09:49:31 UTC） | +57.786 USD₮0（返済 905.27・担保 854.36 WHLP） | 0.2991 HYPE（339 gwei、ブロックの先頭） | 清算の取り手（下） |
| hyperevm（表では hyperliquid とも出る。同じチェーン） | 同上 | 0x6d6d696e16b03635c9299bc59d3a072f16610af2c603560716fdfc6f21fad0b6（ブロック 54729854、2026-12-24 05:24:32 UTC） | +62.489 USD₮0（返済 1,775.15・担保 1,637.87 WHLP） | 0.7050 HYPE（567 gwei、ブロックの先頭） | 同上 |
| ethereum | 0x10629a41… → 0x0c9a3dd6…（0xc16ae7a4） | 0x04b5094d82ae2b73b004d4244fe7a0df961cac9c6ae3fe4ac01de7004a066985 | 2 種類のトークンが +0.588・+0.592（値段は読んでいない） | 0.0000455 ETH | 台帳にある呼び出し先（batch-20261222-2205-skim・1350-replay）。端数 |
| cro | 4 人の送り主 → 0x3417ef71…（0x00000000） | 0x9c12e95ce0ba…・0xaecd901f215c…・0xca68d30e05b1…・0xe45cf64d13a3… | USDC +0.0102〜0.0315、1 件は WCRO +0.5226 | 0.30〜0.46 CRO | 残りはガスと同じ桁（earners/cro-0x59c76ef8 と同じ呼び出し先）。まねない |
| bsc | 0x227e8b41… → 0x5994814f…（0xf2c42696） | 0xffb18d92b904… | −4,500（0x3b4de3c7…）・+118.60 USDT | 0.0000831 BNB | 片道の売り（在庫）。まねない |
| berachain | 0x09cffa2b… → 0xe301e48f…（0x5023b4df） | 0xfe9355dd2b80… | +0.0003（0x0555e30d…、8 桁）・−13.757（0x779ded0c…） | 0.000536 BERA | 片道の両替。まねない |
| arbitrum | 0xee79e2c9…（契約の作成） | 0x6182886f91f7… | 送り主に動きなし（124 ログ） | 0.000106 ETH | 作成の中で清算する形。受け取りは別の口座（未確認） |
| unichain | 0x492539f4… → 0x6cef9a1c…（0x875ee8c4） | 0xb7cf9b270182… | 動きなし（42 ログ） | 0.00000225 ETH | 候補でない |

残り 2 件（base の euler_v2 の 1 件ほか）は読んでいない＝未確認。
