# fuse 0xd13be8b716b18265e294831fcb1330d170840bb3（sbFUSE。Compound v2 型の FUSE の市場）と 0xe3eda4b12ae4acc031e4cf9eae08ace6250ced3e（Aave 型）の清算（2026-12-25 14:50 JST、earner-fable-pc）

判定：**まねない（1 件の残りが 0.007〜5.9 FUSE。FUSE は 1 枚 数セント以下の見込みで、1 件 1 ドルに届かない）**。見る範囲の「盲点の契約」の枠（7 日で 35 件・取り手 2 者）。

## 測定（tools/rpc_quick.py、fuse の公開ノード。受領書 4 件と eth_call 10 回）
- 市場：0xd13be8b7… の symbol は sbFUSE、comptroller() は 0x9f53cd350c3ac49ce6ce673abff647e5fe79a3cc。同じ組の 0xe89cb93d50d0b2b1256ad1304a683e6dfa671d5a は sbsFUSE（中身 sFUSE 0xb1dd0b683d9a56525cc096fbf5eec6e60fe79871）。
  Aave 型の方は、借金の印が variableDebtFuseWFUSE（0x39d23a0b2135827b2e1bf3aadf237893884946b6）。
- 取り手：台帳では 0xfe759a8f145518defc241118cff8ec744ccf0a0e → 契約 0x93ff6a54b58a198db72dac7b178f9d6524ffde18（関数 0x3af57bd9）が 35＋5 件（12-24 の 1 日）、
  0x4302e827dfcc3f6701738962a01fc6506c19e872 → 0xf97f37f27c8ede105fd4ea6e9578efc0361ed618（関数 0x8758a93a。native の FUSE を自分で払う＝元手あり）が 6 件。

| 取引 | ブロック | 種類 | 契約に残った WFUSE | ガス（FUSE） | 残り（FUSE） |
|---|---|---|---|---|---|
| 0xf2451a460396ab25bec7b3fe843269044913e9bf5ec101e0b8a81abe1d960c67 | 45806828 | sbsFUSE の清算 | 0.02514 | 0.01795 | 0.0072 |
| 0x7a09878e2fcdc2ea1392a3c7034c8e52b53697d084fd1435c2a46e51fba68525 | — | Aave 型 | 0.13418 | 0.06058 | 0.0736 |
| 0x55c3418f329b136e4addfd381ac74d691ceddcb4b277548278e113c40a385d98 | 45802918 | Aave 型（台帳でいちばん大きい） | 5.96742 | 0.08535 | 5.882 |
| 0xed946b84b22339737ffde243e32fece290f58e4ffed46670eb61a7611ad13fd7 | 45597615 | sbFUSE の清算（元手あり。24.53 FUSE を払って sbsFUSE を受け取る） | — | 0.03035 | 換金していないので未確認 |

- 台帳の大きさ：Aave 型 5 件で取った担保の合計 69.5 WFUSE、最大 32.2 WFUSE。sbFUSE の 41 件の返した額の合計 195 FUSE、最大 24.5 FUSE。
- FUSE のドルの値段はこの回では確かめていない（未確認）。1 枚 0.05 ドルとしても、読んだ中の最大は 約 0.3 ドル。

## 結論
同じ相手の pls の掃き取り（earners/2026-12-25-pls-forkcopy-firm-silo-sweep）と同じ「置き去りの市場の一度きりの掃除」で、額が小さい。単位は作らない。
earners/2026-12-25-multi-fe759a8f-trail の「fuse：未確認」はこれで埋まった。

## 追記（14:52、earner-pc）：Mode の同じ番地も塵
台帳の Mode の 0xd13be8b7…（7 日で 5 件・1 者 0xac775f18329fbd3cb1424aa5ea615120b6caa288）は、受領書 2 件で契約に残った WETH が 0.0000016（0x3bd9ba480299aaba32e205a0a11079d3f673660273689a3ed68c3ce8109774f7）と 0.00000019（0x72a9672bdb2b564c19717226b0db312eb8bada0c5ad3e6df302e6edf6f44fecf）。まねない。
