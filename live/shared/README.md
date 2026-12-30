# 共有の実行契約（SharedExecutor）— チェーンごとに 1 つ、bot は手順だけを渡す
12-24 オーナー指示「1 市場＝1 bot＝1 契約でなくてよい。複数掛け持つように」「2 で」。bot ごとのデプロイ代（1 本 平均 0.17 ドル）を無くすための形。

## 使い方（作り手）
0. 試算のプラスがまだ無い単位は、見込みの票（`bots/<単位>/prospect.json`）が `python tools/prospect.py bots/<単位>` を通ったものだけがつながる・置かれる（12-31 オーナー決定。`live/ai_live.py` の no_ticket）。試算でプラスが出た単位は、票が無くてもつながる。
1. `bots/<単位>/live/live.yaml` に次の 4 行だけを書く（Contract.sol は置かない）。
   ```
   guarantor: atomic_revert
   entry: run
   shared: executor
   chains: [base]
   ```
2. 依頼（intents）の data は `run(Step[] steps, address profitToken, uint256 minProfit, address[] sweep)` の呼び出し（番号 0x9a3adb86）。
   - Step = (to, cb, balToken, pos, data)。to を data で呼ぶ（value は常に 0）。
   - cb：その手順の間に呼び返してくる相手（フラッシュローンの貸し手・スワップのプール）。無ければ 0。**書かないと呼び返しは断られる。**
   - balToken が 0 でなければ、data の pos バイト目から 32 バイトを「契約が今持つ balToken の残高」に書き換えてから呼ぶ（例：全部売る・全部送る。引数が 1 つ目なら pos = 4、2 つ目なら 36）。
   - profitToken は CASH（ラップした native・WETH・USDC・USDT・DAI）。minProfit は 1 以上で、ガス代より大きくする。届かなければ全部取り消し。
   - sweep：途中で残りうるトークン。終わりに owner へ送る。CASH 以外が残る手順は、送る係の閉じ込めの確認で断られる。
3. 呼び返しの中の手順は、貸し手に渡す data に入れる：
   | 貸し手・プール | 渡す data | 返し方 |
   |---|---|---|
   | Aave v3 flashLoanSimple・v2/v3 flashLoan、ERC-3156 | abi.encode(Step[]) | 契約が元本＋手数料を承認する |
   | Morpho の flashLoan・liquidate の呼び返し | abi.encode(返すトークン, Step[]) | 契約が承認する |
   | Balancer v2 | abi.encode(Step[]) | 契約が元本＋手数料を送る |
   | Uniswap v3・PancakeSwap v3・Algebra の swap | abi.encode(Step[])（空でもよい） | 契約が払う側のトークンをプールへ送る |
   | Uniswap v3・PancakeSwap v3 の flash | abi.encode(借りた token0 の額, token1 の額, Step[]) | 契約が元本＋手数料を送る |
   | Uniswap v2 の flash swap | abi.encode(Step[]) | 手順の中で自分で返す |
   ここに無い呼び返しが要る市場は、今までどおり自分の Contract.sol を書く。
4. 契約の番地は `live/ai_shared.json`（{チェーン: 番地}、送る係だけが書く）。まだ無いチェーンでは、paper の試算は state override（番地は何でもよい。実行後のバイトコードを置く）で行う。
5. bot は自己完結のまま：手順を組むコード（abi の符号化）は単位の中に書く。共通のライブラリにしない。

## 守り（変わらないもの）
- run は owner（KMS のアドレス）だけ。利益が minProfit 増えなければ取り消し＝失うのはガス代だけ。
- 送る係（live/ai_live.py）の関門・送る直前の試算・閉じ込めの確認・1 回と 1 日の金額の上限・停止スイッチ・AUTO_RELEASE はそのまま通る。
- 共有の契約は、判定役が中身を確かめて `live/ai_reviewed.json` の `_shared_executor` に「sha256:<今の版>」を書くまで、置かれない・使われない。
  契約を 1 字でも変えると、もう一度審査が要る（その間、共有の単位は送らない）。
- 共有の単位の審査の相手は unit.py（手順を作るプログラム）。審査の文に sha256 があれば、変わったらつなぐ前にもう一度審査。

## 今の版
sha256:f2aa0d8fb8ac7a0c7a6d169873283ead87a24d039bf4f8251b16710da94182cc（12-24、会話の Claude が作成。**12-24 18:50 に判定役が審査して通した**。中身は live/ai_reviewed.json の _shared_executor）
テスト：live/shared/test/Executor.t.sol（forge、9 本）・Callbacks.t.sol（判定役、8 本）・tests/test_shared_executor_1224.py。
