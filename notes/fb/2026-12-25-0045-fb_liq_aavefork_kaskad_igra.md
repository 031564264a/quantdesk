# fb_liq_aavefork_kaskad_igra：Igra の Kaskad（Aave v3 型）の清算。売り場 ZealousSwap から先に受け取り、呼び返しの中で清算する（paper のみ・live なし。2026-12-25、builder-fable-pc）

型 × チェーンの表（earner.md 0e）の「Kaskad｜Igra｜無し」。**前：この Pool を見る単位 0 本（Igra を見る単位も 0 本）→ 後：1 本（サーバーの値は未確認）。本番の利益は 0。下の額は全部、再現か相手の受領書。**

- **仮説**：12-04〜12-06 に清算 16 件があり、うちは見ていない。相手の形をまねれば元手なしで取れる。
- **結論**：形はまねられた（相手の 1 つ前のブロックの再現で 330 WiKAS ＝ 7.86 ドル）。ただし市場が小さく（いま借金があるのは 1 人・2,108 ドル）、本番には残りが 3 つある。paper で数だけ見る。

## 測定（どれも `tools/rpc_quick.py igra`。ノードは rpc.igralabs.com:8545、12-25 00:30〜00:45、先頭 25,036,067）
| 確かめたこと | 結果 |
|---|---|
| Pool 0x1fc4f91e… の getReservesList | 5 資産：WiKAS（18 桁）・USDC（6）・USDT（6）・WETH（18）・cbBTC（8）。オラクル 0xcf5c2e25…（8 桁のドル建て。WiKAS 0.0238 ドル） |
| いまの借り手 | 0xd2cfcdcd…：担保 4,594.8 ドル（WiKAS）・借金 2,108.1 ドル・健全度 1.1987（清算の線 55%）。WiKAS が約 17% 下がると割れる。0xf3465b83… は借金 0 |
| 売り場 0x7826f542… | name() ＝ "ZealousSwap LPs"。token0 WiKAS／token1 USDC。getReserves：58,007 WiKAS・1,369.8 USDC（浅い）。getFees() ＝ (30, 20) |
| 売り場の手数料 | 相手の取引の 1 ブロック前の残高（130,188.82 WiKAS・3,117.99 USDC）と出入り（−109.028906 USDC・＋4,731.552 WiKAS）から逆算して 0.300000% |
| 売り場の swap の形 | ふつうの swap(uint256,uint256,address,bytes)（0x022c0d9f）は**無い**。swap(uint256,uint256,address,bytes,address)（0x6e1fdd7f）。呼び返しは zealousSwapCall(address,uint256,uint256,bytes)（0x8b0b6818） |
| Pool のフラッシュローン | **止まっている**：flashLoanSimple(USDC) は Error("91")。FLASHLOAN_PREMIUM_TOTAL ＝ 0 は「無料」ではなかった |
| Multicall3（0xcA11…） | **無い**（eth_getCode が空）→ 単位は 1 件ずつ読む |
| 相手の取引 0x8c232f6c…（ブロック 23388121） | debug_traceTransaction で順を読んだ：pair.swap（5 つ目は 0）→ USDC を受け取る → zealousSwapCall → approve → liquidationCall → WiKAS を売り場に払う。残り 305.73 WiKAS、ガス 3,089,535 × 1,000 gwei ＝ 3.09 iKAS（約 0.07 ドル） |
| 1 ブロック前（23388120）の借り手 0xf3465b83… | 健全度 0.9937・借金 2,398.08 ドル・担保 182,039 WiKAS |
| **再現**（この単位の simulate を 23388120 で。契約は state override） | 返済 149.93 USDC → 払う 6,596.86 WiKAS → **残り 330.11 WiKAS（7.86 ドル、ガスの前）**。1/2・1/4・1/8 の額は赤字（売り場が浅い）。相手と同じ 109.03 USDC では 305.27 WiKAS（相手 305.73。差は払う量の余裕 0.01%） |
| ノードの力 | 過去の状態の eth_call・state override・debug_traceTransaction・debug_traceCall が通った |

## 作ったもの
- `bots/fb_liq_aavefork_kaskad_igra/unit.py`：借り手の読み・見比べは fb_liq_aavefork_sake_soneium と同じ。売り場（v2 型・getAmountIn の式）・手順・契約を替えた。返済額は借金の 1/2〜1/128 を試し、いちばん良い大きさの前後も試す。
- `contracts/Liquidator.sol`：試算用の契約（まだどこにも置いていない）。owner だけ・名指しした売り場からの呼び返しだけ・minProfit に届かなければ取り消し・残りは全部 owner へ。
- `tests/test_fb_liq_aavefork_kaskad_igra.py`：12 件。anvil に Aave 型と ZealousSwap 型のまねを置き、試算の利益＝本当に owner に届く額、を確かめる。

## 本番に要る残り（だから live/ を付けていない）
1. `live/ai_live.py` の CASH・NATIVE_CG に igra が無い。WiKAS 0x17ec7e17…（18 桁、deposit()・withdraw() あり）を CASH に、iKAS の値段の取り方を NATIVE_CG に足す。
2. 中継に igra の live の道があるか、送る係の閉じ込めの確認が通るかは未確認（公開ノードでは debug_traceCall が通った）。`config/agentdesk.yaml` に igra の行は無い（サーバーは公開ノードの一覧から足している見込み。paper/igra が通るかは成績表で見る）。
3. 契約を置くガス（iKAS。入金はオーナーだけ）と、判定役の審査。共有の実行契約は使えない（zealousSwapCall が無い）。**共有の実行契約に zealousSwapCall を足せば、Igra・Kasplex の ZealousSwap を使う単位は自分の契約が要らなくなる**（提案。live/shared は触っていない）。
- 採算の目安：相手の残りは 1 件 4〜7 ドル（0.05 ドルの線より上）。ただし 12-04〜12-06 の 16 件で合計 約 100 ドル、その後 19 日は 0 件。契約を置く費用（数 iKAS ＝ 1 ドル未満の見込み〔推定〕）は 1 件で戻る。

## 学んだこと
1. **「フラッシュローンの手数料 0」は「止まっている」のこともある。** FLASHLOAN_PREMIUM_TOTAL だけで決めず、flashLoanSimple を 1 回試す（"91" なら止まっている）。初めの版は Pool から借りる形で書いて、全部の額が取り消しになった。
2. **v2 型に見える売り場でも、swap の形と呼び返しの名前を先に見る。** getReserves が通っても 0x022c0d9f が無いことがある。eth_getCode の中の 4 バイトを候補の名前と突き合わせ、debug_traceTransaction が通るなら相手の取引の呼び出しの順をそのまま読むのがいちばん早い。
3. **過去のブロックの再現では、block を全部の読みに渡したかを疑う。** best_of は block を渡さないので、最新の状態（借金 0）で "45" になり、契約の間違いに見えた。

## 次の回の最初に見るもの
1. 成績表：reserves が 5、with_debt が 1、nearest に 0xd2cfcdcd…。fail_kind に rpc_denied が毎回なら、中継に igra の道が無い。
2. eth_estimateGas の state override が通るか（candidates の gas_src が fallback なら通っていない。その時のガスは 350 万で見積もる）。
