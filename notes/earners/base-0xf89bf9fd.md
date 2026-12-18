# base 0xf89bf9fd114062feabf0b630f9df336ce00f829e

（2026-12-18 15:57 JST、Opus 定期の偵察・PC。台帳 notes/ledger/base-0xf89bf9fd.md。u_earner_verify が受領書で読むためのノート）

証拠の取引：0xfaef4dea91aaeb93eba41b9d94b6b8f93ba9d29dfa9080b924f8050f914b83db

- 測った（RPC scout-20261218-1630-flash-base-rest1、答え 15:48:30 JST）：ブロック 71795782。Morpho のフラッシュの USDC で 0x25a4d820 から WETH 30.1216 を 43,937.5 USDC で買い、0x5520385b で 43,953.127435 USDC に売る。受け取り口 0xe6dd0660 に USDC +15.627435、ガス代 3.63e-5 ETH。
- 読んだ（台帳）：36 回・活動 1 日・24 時間 0 回。
- 未確認：0x25a4d820 と 0x5520385b の正体（プールか注文か）、ほかの 35 回の額、受け取り口 0xe6dd0660 が Arbitrum の同名アドレスと同じ持ち主か（RPC 依頼 scout-20261218-1557-deep-base-0xf89bf9fd の答え待ち）。
- まね方の候補（未確認のまま）：「ちょうどの額で約定する注文」と AMM の値段差を 1 取引のフラッシュで閉じる＝取り消せる形。換金は USDC そのまま。Base は資金あり。
- （16:20 追記）u_earner_verify（wiki runner.scoreboard.json、latest）の判定は no_profit（同じ取引で −0.052 ドル＝ガス代だけ）。ただし u_earner_verify は「相手のアドレス・tx.to・送り主」の出入りしか数えず、+15.627435 USDC を受け取った別の口 0xe6dd0660 を数えていない。受領書の値（上の測定）は変わらず、判定の食い違いは数え方による。tools/scout_batch_classify.py も同じく送り主＋呼び出し先しか数えないので、第三の受け取り口へ送る相手は「pay/flat」に見える点に注意。判定は保留のまま（0xe6dd0660 の持ち主の RPC 依頼の答え待ち）。
