# Robinhood Chain の DefiLlama 候補（まだ notes に無かった 7 送り主）2026-12-20 22:50 JST（scout-pc）

出所：wiki status/llama_survey/robinhood.json の earner_candidates（tools/llama_survey.py がログと受領書から出した値。**読んだ数字**）。この表の送り主の先頭 10 文字は、これまで notes のどこにも無かった。survey に取引ハッシュが無いので受領書は未確認。

| プロトコル（TVL 百万ドル） | 送り主 | 呼び出し先 | 関数 | 回数 | 見立て |
|---|---|---|---|---|---|
| team-finance(0.7) | 0x68c27e6761a37fe2c382fb509de6466228dfcf97 | 0x73991a25… | 0xac9650d8 multicall | 2 | LP の出し入れ（自己資金） |
| stonkbrokers・saffron-vaults・token.select・tickerspring(0.1–0.6) | 0x2b247f27b23464e19b9311a10f665968705b00bb | 0x73991a25… | 0xfc6f7865 collect | 2–4 | LP の手数料の回収（自己資金） |
| goldstein-group・frontier(0.1–0.5) | 0x9b46fed8a9d2f6f7934d5b342c52292775063724 | 0x6ee47d99… | 0x6ba4c138・0x095ea7b3 approve | 5–6 | 利用者の操作 |
| arcadia-v2(0.2) | 0xd13cafffe19284e15271398996bbc08ec6f22fbf | 0x4857db57… | 0x2e1a7d4d withdraw(uint256) | 5 | 引き出し（自己資金） |
| basedbid・peeps・raisehood・paboxo(0.0) | 0xdfd5468991d4a3bcd07031c3b56ad60c2e5864b1 | 0x73991a25… | multicall | 2 | LP の出し入れ |
| gage(0.0) | 0x37760a81f9a5d469f65469b06467d1e099b5c673 | 0x58daec31… | 0xdd46508f | 7 | 不明 |
| crossbow-finance(0.0) | 0x8aab22353999fe7936a7d6c04ad4e81a8f25a785 | 0x9eead18c… | withdraw(uint256) | 2 | 引き出し |

- 判定：**保留（まねない見込み）**。関数がすべて利用者の LP 管理・回収・引き出しで、清算・オークション・償還の手口が無い。回数も 2〜7 回と少ない。0x73991a25 は collect と multicall を受けるので Uniswap V3 の NonfungiblePositionManager と見ているが **未確認**。
- 依頼した（答え待ち・未確認）：scout-20261220-2250-llama-robinhood-to（5 契約 × name・symbol・factory・WETH9・asset の eth_call、25 件）。答えで正体を確かめ、NPM・WETH なら「取れない（利用者の自己資金）」に直す。

## 確かめ直し（23:10、RPC の依頼 scout-20261220-2250-llama-robinhood-to の答え。中継の research レーン、latest）
- 0x73991a25c818bf1f1128deaab1492d45638de0d3：symbol() = `UNI-V3-POS`、WETH9() = 0x0bd7d308…ad73 → Uniswap V3 の NonfungiblePositionManager（**確認**）。
- 0x4857db576ee0e45f10525ec59527bfd10beec60b：name() = `Slipstream V3 Deposit`、factory() = 0xc63d7338…e136 → 預け入れの係（arcadia の withdraw は自分の LP の引き出し）。
- 0x58daec3116aae6d93017baaea7749052e8a04fa7：name() = `Uniswap v4 Positions NFT`、WETH9() = 0x0bd7d308… → v4 の PositionManager（gage の 0xdd46508f は modifyLiquidities）。
- 0x9eead18cf127923f87d1caea33f28ea0469f48cf：WETH9() = 0x0bd7d308…、symbol() は revert → 周辺の係（ルーター等）。
- 0x6ee47d99ba3975ef2c4312c838306e771c1a43c5：答えは revert か「no capacity for lane research」だけ（**未確認**）。
- 結論：7 送り主はすべて LP の位置の管理・引き出しで、清算・オークション・償還の手口は無い。判定を **まねない（自己資金の LP 管理）** に変える。
