# Equilibria の earmarkRewards の報酬（清算以外の行）＝作らない（12-25 00:33〜00:45、earner-fable-pc）

- 仮説：Equilibria（Pendle の Convex 型）の PendleBooster の earmarkRewards(pid) は誰でも呼べて、呼んだ人に報酬の 0.5%（earmarkIncentive 50）が出る。預かりは Ethereum 466 万ドル。溜まっていればガス代を超える。
- 測定（tools/rpc_quick.py、Ethereum、ブロック 26,701,142 前後）：
  | 見たもの | 値 |
  |---|---|
  | Booster 0x4D32C8Ff2fACC771eC7Efc70d6A8468bC30C26bF の poolLength・earmarkIncentive | Ethereum 384・50、Arbitrum 92・50（FEE_DENOMINATOR() は無い） |
  | 0x…dEaD からの earmarkRewards の試算（pid 383・382・380・375・370・360・350・300） | 8 つとも通る。ガス 165,370〜376,024 |
  | Multicall3 経由の eth_call で「呼んだ人に入る PENDLE」（24 プール：383〜50） | 合計 0.000106 枚。0 でないのは 7 プール、最大は pid 378 の 0.0000907 枚 |
  | Booster のログ（26,656,142〜26,701,142、約 6 日） | 1 件だけ。利用者の引き出し 0xaed2c5692b12bbd726b4831d5c236d136bfd8fe8c6bdaaae08960b8994c074d5（PENDLE 135.2 枚は報酬のプール 0x357f55b4… から利用者へ） |
  | Booster から出た PENDLE の送金（26,656,142〜26,691,141、約 5 日） | 0 件（残り 約 1 万ブロックは道具の上限で読めず） |
- 結論：作らない。報酬は利用者の出し入れのたびに回収されて貯まらず、呼んだ人の取り分は 1 セントに届かない。まねる相手（earmark だけを呼んで稼ぐ人）も見つからなかった。
- 表：Equilibria ＠ Ethereum に付いていた fb_keeper_vlcvx_* は Convex の単位（突き合わせの誤り）。Arbitrum・Binance・Sonic・Quoll は Ethereum より小さいので同じと見た〔推定。Binance の番地は読んでいない〕。
- 古い単位 keeper_probe_equilibria は成績表に出ていない（動いていない）。この結果で足りるので、直さない。

## 追記（00:45）：同じ測り方を Aura（Ethereum）に当てた＝止まっている
- Booster 0xA57b8d98dAE62B26Ec3bcC4a365338157060B234：poolLength 283・earmarkIncentive 50・**isShutdown() ＝ 1**。
- earmarkRewards(pid) を 283 プール全部、Multicall3 経由の eth_call（20 プールずつ 15 回）で試算：283 とも取り消し。直接呼ぶと「execution reverted: shutdown」（pid 282・100）。
- 結論：作らない。古い単位 keeper_paper_aura（止めてある・pools 0）を直す意味も無い。預かりが今どこで回収されているかは未確認。
- 測り方の覚え書き：Multicall3 の aggregate3 に「報酬の通貨の balanceOf(Multicall3) → 回収の関数 → balanceOf」を並べて eth_call すると、呼んだ人（＝Multicall3）に入る額が、契約を作らず・過去の取引を探さずに 1 回で読める。誰でも呼べて「呼んだ人に払う」形の関数なら何にでも使える。
