# fb_liq_aave3_scroll：Scroll の Aave v3 の清算（契約つき・審査前・未デプロイ。2026-12-24 19:10 JST、builder-fable-pc）

earner.md 0e の 1 行（notes/coverage/type_by_chain.md「Aave V3｜Scroll｜175,412 ドル｜無し」）。bots/fb_liq_aave3_linea の写し。契約は同じファイル（sha 同じ。tests が比べる）。
まねた相手：契約 0x167cb4765161f04fe4f4b980af178173cca00244（notes/earners/2026-12-17-scroll-0x167cb476.md）、取引 0xdf1c244b2d75df501b3007cbbb3f0506a612a9d9a717d84c891db117fb607da7。

- **仮説**：Linea と同じ形（Pool 自身のフラッシュ → 清算 → SyncSwap の Classic のプールで売る）が Scroll でもそのまま動く。
- **測定**（tools/rpc_quick.py、Scroll の公開ノード）：相手の取引（ブロック 36802329）の 1 つ前のブロック 36802328 に、自分の契約を state override で置いて eth_call。
  借り手 0x33b85dfa82dbc323405a1814581f32fba04a21a2、担保 WETH・借入 USDC。
  | 返済 | 道 | 残り（USDC、ガスの前・未実現） |
  |---|---|---|
  | 1,133.792182（相手と同じ額） | SyncSwap 0x814a23b0（種類 4） | **+43.094905** |
  | 566.896091（半分） | 同じ | +24.410496 |
  | どちらも | Uniswap v3 0x813df550（種類 0） | 取り消し（理由は未確認） |
  相手はサーバーの測定で +61.21 ドル（返す分だけ売って残りを WETH で持つ形。こちらは全部 USDC に売るので、売りの値下がりの分だけ少ない）。
  1 つ前のブロックでもう清算できた＝相手は「割れた直後」ではなく少なくとも 1 ブロック後に取った。何ブロック残っていたかは未確認。
- **前 → 後**：fb_ の単位で Scroll の Aave v3 を見るもの 0 → 1。
- **結論**：作る。取り合い（同じブロック〜直後）なので、勝てるかは race_cum で見る。

## 確かめた番地（全部 eth_call。12-24 18:45〜19:00）
| もの | 番地 | 確かめ方 |
|---|---|---|
| Pool | 0x11fCfe756c05AD438e312a7fd934381537D3cFfe | getReservesList() = 5（WETH・USDC・wstETH 0xf610a9df・weETH 0x01f0a316・SCR 0xd29687c8。symbol() で確認）、FLASHLOAN_PREMIUM_TOTAL() = 5 |
| 相手のプール | 0x814a23b053fd0f102aeeda0459215c2444799c70 | token0 = USDC・token1 = WETH、vault() = 0x7160570b…、poolType() = 1、master() = 0x608cb7c3…。factory() は取り消し（SyncSwap は master）。getReserves = USDC 約 130,900・WETH 約 83.4 |
| SyncSwap の Classic の工場 | 0x37BAc764494c8db4e54BDE72f6965beA9fa0AC2d | getPool(WETH, USDC) = 0x814a23b0。wstETH・weETH・SCR の組も返る |
| Uniswap v3 の工場 | 0x70C62C8b8e801124A4Aa81ce07b637A3e83cb919 | getPool(WETH, USDC, 500) = 0x813df550…、3000 = 0x7211c32b…、(WETH, weETH, 100) = 0xd05eabf5… |
| USDT | 0xf55BEC9cafDbE8730f096Aa55dad6D22d44099Df | symbol() = USDT |
| Multicall3 | 0xcA11bde05977b3631167028862bE2a173976CA11 | eth_getCode 3,808 バイト |

## 正直な見込み・重なり
- ふだんの日は 0〜0.04 ドル（12-24 の 24 時間は 1 件 +0.04 ドル、ブロック 37138146）。値下がりの日に 1 件 15〜61 ドルが 1〜2 件（12-17）。借入の合計は約 17.5 万ドルの小さい市場。
- 同じ Pool を cx_scroll_liquidator_mirror（paper）と本番の liq_flash_l2（targets.json）も見ている。この単位が足すのは、相手と同じ SyncSwap で売る契約つきの試算。既存の 2 つとの試算の差は測っていない。
- 送る係の CASH の scroll は WETH・USDC だけ。wstETH・weETH・SCR が借入の清算は利益がその通貨で残るので、送る係が止める（閉じ込めの守り）。

## 未確認
サーバーの中継（paper/scroll）での動作と 1 回の時間。借り手の一覧（種なし。古い側へ 3,700 万ブロックのさかのぼりは 1 回 2 万ブロックで約 15 時間の見込み。中継が 5,000 ブロックの幅を断れば半分ずつになりもっと掛かる）。
Uniswap v3 の道が取り消しになる理由。各通貨でプール自身のフラッシュが許されているか（USDC は上の再現で通った）。

テスト：tests/test_fb_liq_aave3_scroll.py 29 件・スキップ 0（anvil・solc で契約を本当に動かす 5 件を含む）。
