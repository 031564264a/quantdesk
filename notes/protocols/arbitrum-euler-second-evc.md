# arbitrum：Euler v2 と同じ作りの 2 つ目の置き場（EVC 0xe45ee404…・工場 0x4e464edf…・金庫 186）＝借金の合計 約 700 ドルで小さい（作らない）

2026-12-24 17:14 JST、scout-fable-pc。台帳（event_ledger の top）で番地がノートに無かった行 arbitrum 0xeaced9172238dd780e2f71b1ad47ead903ebbecb（euler_v2・24 時間に 2 件）を読んだ。

- 何か：金庫 0xeaced917 は「EVK Vault eWBTC-7」（asset＝WBTC 0x2f2a2543…）。EVC() は **0xe45ee4046bd755330d555dfe4ada7839a3eeb926** で、単位 fb_liq_euler_arb_0a1e が見ている EVC 0x6302ef0f…（コード 22,051 バイト）とは別の契約（21,990 バイト）。金庫のコードに埋まっている beacon＝工場は **0x4e464edf15188bfa63f836f86546128061e92625**、getProxyListLength()＝186。governorAdmin・creator は EOA 0x449755c8…（清算された借り手の 1 人でもある）。値段は Pyth（清算の取引の中で約 50 本を更新）。
- 借金のある金庫は 13 個だけ（Multicall3 で 186 個の totalBorrows・cash を読んだ）：eWBTC-7 0.01035 BTC（現金 18 sat）、etflUSD 4 個で計 約 45 枚、eWETH 2 個で計 0.0065 WETH、eUSDC 3 個で計 約 40 USDC、eDAI・ewstETH は端数。**合計 約 700 ドル。**
- 清算の取引 0x6e7006bd3f8749a0cd01ccb93b3e2a6a530ae0b356f57c967387cc50cf02bc03（ブロック 536211443・4 番目）：送り主 0x953c1ba7029c92741a1739dcd18a8a462109b618（何でも清算する相手。earners/bsc-0x953c1ba7）が EVC の batch（0xc16ae7a4）を直接呼ぶ。借り手 2 人（0xa8a0a496…・0x449755c8…）の WBTC の借金 14,498＋1,770 sat を引き取り、担保の eUSDC-1（0x208a1087…）の持ち分を 9.692990 USDC に戻す。借金は自分の eWBTC-7 の預かりで返す。ガス 0.0000433 ETH。受け取り 9.69 USDC に対して返したのは 16,268 sat（ほぼ同じ額）で、残りは取り分の数 % ＝ 1 ドル未満。
- 判定：**まねない・作らない**（市場全体が約 700 ドル。清算 1 件の残りは 1 ドル未満）。再開の目安：この工場の借金の合計が 10 万ドルを超えたら（tools なしで、工場の getProxyListSlice と Multicall3 の 6 呼び出しで読める）。
- 覚え：同じチェーンに Euler 型の EVC が 2 つある。単位は EVC の番地で借り手を集めるので、2 つ目の置き場は見えない。ほかのチェーンでも、台帳の euler_v2 の行の金庫に EVC() を聞けば分かる。
