# 時間で値段が下がる競売と盲点の契約（2026-12-23 06:12 JST、earner-pc）

## Ajna の準備金の競売（1 時間ごとに値段が半分になる。AJNA を燃やして準備金を受け取る）→ 閉じる
- 仮説：誰も競売にかけていない準備金が、プール全体では溜まっている。
- 測定：公開 RPC の eth_call（poolReservesInfo、06:05）。全プールを読んだ：Ethereum 224・Base 161・Arbitrum 70。
| チェーン | 換金できる通貨の未請求の合計 | いちばん大きいプール |
|---|---|---|
| Ethereum | USDC 10.82・DAI 4.90・aEthUSDC 3.39・USDT 0.36・AJNA 20.8 枚 | 0x5503364c（USDC 8.44） |
| Arbitrum | USDC 10.32・WETH 0.0002 | 0x71050123（USDC 9.98） |
| Base | USDC 0.003（競売中 1.69）・WETH 0.0004 | — |
- ほかの大きい数字（STABLE_T・USDf・NOTEAM・oooOOO など）は、値の付かないトークンか、値を確かめていないもの。
- 実際の落札：Ethereum 0x8d7ec2d0…（4.21 DAI、開始から 約 19 時間後）。
- 結論：一度きりで 3 チェーン合わせて 約 30 ドル。AJNA を買って燃やす契約が要り、くり返さないので作らない。

## 盲点の契約（wiki の coverage.md）→ 3 件とも閉じる
| チェーン | 契約 | 受領書 | 呼んだ人に残った額 |
|---|---|---|---|
| base | 0xd90ec9e27c47fdf0f766c0d6fc4f0f47376daa47（Beefy の harvest） | 0xc358ac15…・0x9bae15cb…・0x9d355cd9… | 0.0000307・0.0000025・0.0000006 WETH。ガス 0.0000285・0.0000226・0.0000109 ETH |
| base | 0xb5c2dfcdb21f8fadf8b933b8483d0a8ce32dae22（同） | 0x9c91c764… | 0.0000163 WETH、ガス 0.0000169 ETH |
| base | 0xb864ba2aab1f53bc3af7ae49a318202dd3fd54c2（Compound v2 型の清算） | 0xe390a569… | 0.0000127 WETH、ガス 0.0000097 ETH |

## PoolTogether v5
抽選の報酬は時間で増えるが、くじなので触らない（CLAUDE.md 3 章。protocols/arbitrum-llama-20261219-2345 と同じ判断）。
