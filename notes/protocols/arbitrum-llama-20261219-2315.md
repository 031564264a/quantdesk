# Arbitrum の DefiLlama 調査：61〜182 行（12-19 23:15 JST、scout-pc）

出どころ：wiki 23:02 版 status/llama_survey/arbitrum.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。head 534,786,660・直近 2,000 ブロック・RPC 905 回のうちエラー 30・1,081 行のうち 182 行まで）。ここでは RPC を呼んでいない。前の表（1〜60 行）は arbitrum-llama-20261219-1940.md。

| 行 | プロトコル | TVL(USD) | 判定 | 根拠 |
|---|---|---|---|---|
| 145 | UFarm Digital（v1・v2） | 84,365 | 取れない（LP の手数料の受け取り＝自己資金） | アダプタのアドレスで生きているのは 0x46df84e7 と 0xc36442b4…（Uniswap v3 の NonfungiblePositionManager＝全利用者が共有する契約）。読んだ取引 17 件・送り主 10 人。候補 0xe350f871 は 0xc36442b4 の multicall（0xac9650d8）を 2 回で USDC +0.001448、ガス 0.00000956 ETH ＝自分の LP の手数料の collect。ほかの送り主も collect（0x0ed308c2 は 1 回で USDC +9,978.05＝自分の LP の引き出し）・mint（0x88316456、USDC −200.05 と WBTC −0.0228）・increaseLiquidity（0x219f5d17、WETH −0.0317）で、どれも自己資金の LP。UFarm 固有の送り主は 0x21c47776（0x639b79c8 あて 0x4f6b7df0 を 3 回、トークンの出入り 0、ガス 0.0000344 ETH）＝運営の係とみられる（**未確認**） |
| 174・175 | Snuggle・Mitosis | 46,150・46,101 | 候補なし（no_candidate） | 2,000 ブロックの間に取引 1 件ずつ。片側の受け取りを 2 回以上した送り主がいない |
| 90・95・182 | Tornado Cash・Overtime・Hinkal | 331,721・304,903・43,327 | 触らない（法律） | ミキサー・賭け・秘匿送金（CLAUDE.md 3 章） |

残り 116 行：no_contract_on_chain 47（アダプタのアドレスが Arbitrum に無い）・no_logs 36（アドレスが工場や読み取り用で 2,000 ブロックにイベント無し）・adapter_unreadable 24・no_address 9。

結論：61〜182 行にまねる相手はいない。Arbitrum は 182/1,081 行まで見て、取り手のいたのは Fluid の薄い裁定（既に台帳）だけ。TVL が 10 万ドルを切る行に入っており、候補が出ても共有の契約（Uniswap の NFT 係）の利用者が混ざる。アダプタが共有の契約を指す行は、候補を「利用者」と読む。
