# Arbitrum の DefiLlama 調査：183〜239 行（12-19 23:30 JST、scout-pc）

出どころ：wiki 23:18 版 status/llama_survey/arbitrum.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。head 534,789,873・直近 2,000 ブロック・1,081 行のうち 239 行まで）。ここでは RPC を呼んでいない。前の表（61〜182 行）は arbitrum-llama-20261219-2315.md。

| 行 | プロトコル | TVL(USD) | 判定 | 根拠 |
|---|---|---|---|---|
| 183 | Krystal（Auto-Farm Vault・Community Vault） | 42,765 | 取れない（LP の手数料の受け取り＝自己資金） | アダプタのアドレス 23 のうち生きているのは 8。イベントの出どころは 0xc36442b4…（Uniswap v3 の NonfungiblePositionManager＝全利用者が共有する契約）。読んだ取引 17 件・送り主 10 人。候補 0xbf5ff5dd は multicall（0xac9650d8）2 回で USDC +121.91、ガス 0.0000142 ETH。候補 0xf46ccc8c は multicall 1 回と mint（0x88316456）1 回で USDC +0.0147、ガス 0.0000109 ETH。ほかの送り主も同じ契約で collect（0xfc6f7865、出入り 0）・mint（USDC −450、WETH −0.0000766 と USDT −0.553）・multicall（USDC +524.13／−23.87／+4.34、wstETH +0.0000521）＝自分の LP の出し入れ。Krystal 固有とみられる送り主は 0x2347d3d5（0x0e7edc38 あて performUpkeep 0x4585e33b を 1 回、トークンの出入り 0、ガス 0.0000279 ETH）＝自動化の係（**未確認**）。Community Vault（0xefdf2e68）は 2,000 ブロックにイベント無し |
| 211 | Saffron Vaults | 24,228 | 取れない（同上） | アダプタのアドレス 13 のうち生きているのは 0xc36442b4…（同じ NFT 係）と 0xd4e8582e の 2 つ。読んだ取引 16 件は Krystal の行と同じ送り主・同じ数字（共有の契約の利用者を二重に数えたもの）。Saffron 固有の送り主は無い |
| 185・197・231 | Privacy Pools・Ample・zERC20 | 40,153・32,712・19,767 | 触らない（法律） | 秘匿送金 2・くじ 1（CLAUDE.md 3 章） |

残り 52 行：no_logs 38（アドレスが工場や読み取り用で 2,000 ブロックにイベント無し）・adapter_unreadable 11（PostTechSoFi・OrderNChaos・Hundred Finance・cipher.rip・Jasper Vault・SolidLizard・Magic Land・SwapFish・Zomma・Woken Exchange・BLEX）・no_contract_on_chain 2（Clipper・Solv Protocol）・no_address 1（Pods Finance）。

結論：183〜239 行（57 行）にまねる相手はいない。候補の 2 行はどちらも Uniswap v3 の NFT 係の利用者で、前の表の UFarm（145 行）と同じ読み違い。3 行続けて同じ形なので、サーバーの tools/llama_survey.py で 0xc36442b4…（各チェーンの NonfungiblePositionManager）を「共有の契約」（shared_skipped）に入れると、この種の候補が出なくなる（直すのは偵察役ではなくメタ役・作り手。**提案**）。Arbitrum は 239/1,081 行、TVL 1.7 万ドルまで見て、取り手のいたのは Fluid の薄い裁定（既に台帳）だけ。
