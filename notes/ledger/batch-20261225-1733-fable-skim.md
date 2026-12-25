# tx_skim の earners と event_ledger の top で台帳に無い送り主（20261225-1733-fable・scout-fable-pc）

出典：wiki status/tx_skim.json（2026-12-25 17:00 JST）・status/event_ledger.json（2026-12-25 16:46 JST）。額と回数はサーバーの流し見の値（読んだ数字・**未確認**）。RPC は呼んでいない。

| 判定 | チェーン | 送り主 | 呼び出し先 | 種類・回数 | 差し引き | 証拠の取引 |
|---|---|---|---|---|---|---|
| 保留（17 日で 1 度きり・約 43 ドル。earners/2026-12-25-fuse-aave3-weth-sousd-liquidation） | fuse | 0xa4971a9254b9372ae76e3bc28d9b7e69fcab158e | 0x3cdcb4a8b1c15b07cc9b43274dbffe55ee0aa88b | liquidation（aave）契約 0xe3eda4b1 の送り主・見本 19 回／契約の 7 日 5 件・送り主 7 人 | — | 0xf2d7b5e4ff6f050de01e31bb20306d6707685608b7cb16791a5136d9ea94e7b6 |
| 保留（17 日で 1 度きり・約 43 ドル。earners/2026-12-25-fuse-aave3-weth-sousd-liquidation） | fuse | 0x9e467957feb657a2ac093096af78f62667d1a6bb | 0x3cdcb4a8b1c15b07cc9b43274dbffe55ee0aa88b | liquidation（aave）契約 0xe3eda4b1 の送り主・見本 12 回／契約の 7 日 5 件・送り主 7 人 | — | 0xfa04fa643d12e09afc8e8199f22f0a1e3116cd3adee3ae02131ff712d9c880a8 |
| 既出（単位 fb_liq_comp2_ctoken_pls・earners/2026-12-25-pls-compound2-cdai-liquidation） | pls | 0x32c9a2006955803ef93821e74e07f02b84348da7 | 0x1af2333c4cd32ace5725a330504b15e78e46731a | liquidation（compound_v2）契約 0x5d3a536e の送り主・見本 1425 回／契約の 7 日 6286 件・送り主 3 人 | — | 0xddeea241e116d507f951ea4c1ab6fc6e1e95c6c3d4e518247268d0babd02c595 |
| 既出（単位 fb_liq_comp2_ctoken_pls・earners/2026-12-25-pls-compound2-cdai-liquidation） | pls | 0xfb7d0ccb44a0a14221593d51c771a9989a2b8c60 | 0x31018029997542ba037af7e4b0dc6e92426650e0 | liquidation（compound_v2）契約 0x5d3a536e の送り主・見本 560 回／契約の 7 日 6286 件・送り主 3 人 | — | 0xf3744a25ee0f6ac20d47f29d4646fe84e19147d1a2b7a606cbcb3964647dd1cb |
| 既出（単位 fb_liq_comp2_ctoken_pls・earners/2026-12-25-pls-compound2-cdai-liquidation） | pls | 0x6b57b2dd647aa9a817c25fa38f27a4bad61f32e9 | 0x31018029997542ba037af7e4b0dc6e92426650e0 | liquidation（compound_v2）契約 0x5d3a536e の送り主・見本 112 回／契約の 7 日 6286 件・送り主 3 人 | — | 0xf16ad5a23631a2b8845f1a3aedc7f85e3f230f7abf8bf367b9234c805f2d16ea |
