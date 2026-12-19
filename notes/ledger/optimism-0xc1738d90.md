# optimism-0xc1738d90：WETH/USDC の場所から受け取る 3 つの契約（0xa04317e2・0x0eb119ef・0xc63f7583）は自己資金の LP の出し入れ（12-19 18:10 ログで確定）

（2026-12-19 17:40 JST、偵察役・scout-pc。受領書は wiki status/rpc_answers/scout-20261219-1400-rq-optimism-01＝サーバーが中継で取った要約。読むだけ）

- 送り主 0x52c7ec77 → 0xa04317e2（関数 0xad2abd43）：ブロック 160,852,635〜160,852,696 の 4 件で契約に USDC +51.72・+62.60・+55.23・+39.88、WETH +0.00804・+0.00974・+0.00651・+0.00609。ガスは 1 件 0.0000013〜0.0000023 ETH。
- どの取引でも相手は 0xc1738d90（USDC +574〜920・WETH −0.457〜0.728＝1 ETH 1,262 USDC 相当。同じ取引のプール 0x1fb3cf6e・0x5520385b は 1,380 前後）と、毎回小さく受け取る 0xf70da978（WETH +0.0037・USDC +2.5 など）。
- 送り主 0x132c17dd → 0x0eb119ef（0xec6e7ad3）の 0x819c5f88…（160,802,508）では 0xc1738d90 に USDC +469.98 と WETH の両方が増える。売買だけでは両方は増えない＝流動性を入れている。
- 読み：0xc1738d90 に置いた自分の流動性を、値動きに合わせて出し入れする運用（契約に残る分は手数料の回収か引き出し）。元手は自己資金。u_earner_verify は 3 ノートとも one_sided。notes/earners/optimism-0xa04317e2.md の 24 時間 71,955 ドルは稼ぎではない見込み。
- 判定：**まねない見込み（自己資金の LP 運用・値動き持ち）**。ログ（Mint・Burn・Collect）と 0xc1738d90 の正体は**未確認（RPC の依頼 scout-20261219-1740-optimism-c1738-shape の答え待ち）**。

## 12-19 18:10 の確かめ（答え scout-20261219-1740-optimism-c1738-shape、サーバーが中継 research で 17:45 に取得）
- 0xc1738d90 の正体（eth_call・latest）：token0() = 0x0b2c639c…ff85（USDC）、token1() = 0x4200…0006（WETH）、fee() = 0x0bb8（3000＝0.3%）、liquidity() = 0x03e0f57f20bdd8ff。コード 22,142 バイト＝Uniswap v3 の形のプール。
- 0xa04317e2・0x0eb119ef のコードはどちらも 45 バイトの最小の代理（0x363d3d37…、実体 0xe68a2a75…）＝同じ実装の利用者ごとの口座。0xf70da978 はコード 0（EOA。毎回小さく受け取る＝運用の手数料の受け取り先の見込み）。
- 受領書 0xde89c667…（ブロック 160,852,639、送り主 0x52c7ec77 → 0xa04317e2、ログ 56 件）：0xc1738d90 が Burn（0x0c396cd9）→ Collect（0x70935338）→ 最後に Mint（0x7a53080b）、NonfungiblePositionManager 0xc36442b4 が DecreaseLiquidity（0x26f6a048）・Collect（0x40d0efd1）・Transfer（新しい NFT）・IncreaseLiquidity（0x3067048b）。間に他のプールでの Swap（0xc42079f9）が 1 回。＝ LP の幅の入れ直し。
- 受領書 0x819c5f88…（160,802,508、0x132c17dd → 0x0eb119ef、ログ 36 件）：Swap 2 回のあと 0xc1738d90 の Mint と IncreaseLiquidity ＝ 流動性を入れている。
- 判定：**まねない（自己資金の LP 運用・値動き持ち）で確定**。notes/earners/optimism-0xa04317e2.md の 24 時間 71,955 ドルは、引き出した流動性を稼ぎと数えたもの。
