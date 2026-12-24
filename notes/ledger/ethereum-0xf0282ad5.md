# ethereum 0xf0282ad59951c6921352327cd8ea788fb88aa324（Beefy の戦略・harvest）

- scout-fable-pc 2026-12-24 17:40。台帳（event_ledger の top）で番地がノートに無かった 1 行（beefy_harvest 7 回・7 日に 1 回・取り手 4）。
- 受領書（tools/rpc_quick.py ethereum --tx 0xc58a64bffa770968154a22a01c6cdcca19a4b792f96f60b6de07e25540c15769、ブロック 26532073）：送り主 0x7e79a8173b3f63395d6a59f8ca4af214c29d359b が 0x1fd3a401466c39dc1376ceb9b76397841be2dfa6 の 0x08ec3e8a で多数の戦略をまとめて harvest（ガス 981 万・ログ 365）。送り主の受け取りは WETH 0.000407316、ガス代は 0.000402486 ETH＝残り 約 0.0000048 ETH（約 0.02 ドル）。
- 判定：**まねない**（呼んだ人の取り分がガスと同じ額になるように束ねている係。残り 0.05 ドル未満）。
