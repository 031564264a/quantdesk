# fb_liq_aave3_xlayer：利益を同じ取引で USDC に替えて残す（12-23 builder-fable-pc）

## 仮説
X Layer（okb）の Aave v3 の借入はほぼ USDG・USD₮0 で、どちらも「換金できるお金」（CASH：ラップした native・WETH・USDC・USDT・DAI）に無い。
元の契約（fb_liq_aave3_linea と同じ AaveForkLiquidator）は利益が借入の通貨のまま残るので、送る直前の「閉じ込めの確認」で主な清算が 1 本も送れない。
返したあとの残り（利益）を同じ取引で USDC に替えれば送れる形になり、替える費用は小さい（USDG/USDC・USDC/USD₮0 のプールは手数料 0.01%）。
手本：bots/fb_liq_morpho_flr（利益を同じ取引で WFLR に替える exit）。

## やったこと
- `live/Contract.sol`：liquidate に引数 `Hop[] exit`（利益の道。借入の通貨 → 受け取る通貨、最大 2 段、空なら替えない）を足した。
  関数は `liquidate(uint8,address,address,address,uint256,(address,uint8,address)[],(address,uint8,address)[],uint256)`。
  - 返したあとの利益（借入の通貨の増分）の全部を exit で替え、受け取った通貨を owner に送る。返り値と minProfit は替えたあとの通貨（USDC）の量。
  - 売り残しは取り消す（error Leftover）：担保（route があるとき、残高が 0 でなければ）・借入の通貨（利益の売り残し）・2 段のときの途中の通貨。
  - exit が 3 段以上、または最後が借入の通貨に戻る道は BadRoute。
  - 呼び返し（uniswapV3SwapCallback）は元のまま：いま自分が始めた swap のプール（curPool）から、清算の実行中（active）だけ。payable なし。ストレージの並びは同じ（slot 0〜7）。
  - 元の行は 1 行も消していない・変えていない。足したコードは 26 行（コメントと空行を除く。テストが fb_liq_aave3_linea との差分で数える）。ファイルの差分は +40 行。
  - 実行後のバイトコードは 7,945 → 9,161 バイト。
- `unit.py`：利益の道を工場 0x4b2ab38d…（getPool）と相手のプールから探す（`exits_for`、2 段まで・3 本まで）。1 本目で道と大きさを決め、残りは最後に比べる。
  利益・minProfit・est_net_usd は USDC で数える（`paid_usd`：オラクルの USDC の値段、無ければ 1 ドル）。借入が USDC・WOKB なら替えない。
  利益の道が無い借入は、試算はするが数えず依頼も出さない（fail_kind sim_revert_route、revert_detail no_cash_exit）。
- テスト（Foundry：anvil・solc 0.8.24。スキップなし）：偽のプールとトークンで、利益が USDC で owner に届く・借入の通貨／担保／途中の通貨が契約に残らない・
  owner の借入の通貨が増えない・USDC の最低利益に 1 足りなければ取り消し・売り残し（利益／途中／担保）は取り消し・呼び返しを他人（別のプール・owner も）が呼ぶと取り消し。

## 測定（公開 RPC rpc.xlayer.tech、tools/rpc_quick.py okb、state override の eth_call、ブロック 77655415 = 0x4a0ed77）
相手の取引 0x1393073663b5758de238e58074a8cac02e6ebc9cd1c6eeffef10f292bc520275 の 1 つ前。借り手 0x0537705b…、担保 xETH、借入 USD₮0、返済 6,278.560399。
担保の道 xETH →（0x6e18cebf）USDG →（0x0cbe0dbe）USD₮0。

| 利益の道 | 残る通貨 | 利益（ガスの前） |
|---|---|---|
| 前：無し（元の契約と同じ動き。新しい契約で exit を空にして再現） | USD₮0 | 372.686701 |
| 後：USD₮0 →（0x0cbe0dbe）USDG →（0xbb9a35f7）USDC | USDC | 372.183524 |
| 後：USD₮0 →（0xeeeb3c1f）USDC（直） | USDC | 372.068706 |

- 替える費用：0.50〜0.62（利益の 0.14〜0.17%）。単位は道を比べて良い方（この例では USDG 経由）を選ぶ。
- eth_estimateGas（直の道）：1,065,029。0.02 gwei なら 約 0.00002 OKB。
- minProfit を 373 USDC にすると NotEnoughProfit(372068706, 373000000) で取り消し（同じブロックで確認）。
- 今のプールの残高（latest）：USDC/USD₮0 0xeeeb3c1f は USDC 約 57.1 万・USD₮0 約 84.9 万、USDG/USDC 0xbb9a35f7 は USDC 約 179.6 万・USDG 約 121.3 万。
  工場の getPool(…, 100) は 3 組とも上のプールを返す。USDC は Pool の資産の一覧にある（オラクルに値段がある）。

## 結論
利益を USDC に替えても、この例で 372.69 → 372.18（−0.14%）。送れる形になった。速さの勝負（44 件中 31 件が同じブロック）は変わらない。

## 判定役への依頼
1. 契約に新しい行（コード 26 行）があるので審査が要る（live/ai_reviewed.json には載せていない）。見てほしい所：`_exit`・`_clean`・liquidate の「足した」と書いた 6 行。
2. live/ai_live.py の CASH・NATIVE_CG に okb を足す：WOKB 0xe538905cf8410324e03a5a23c1c177a474d59b2b（18 桁・price）と USDC 0xb6ceceab302e2e4948951ee7843fc24e92933061（6 桁・usd）。
   live/limits.yaml に okb が無ければ出ない（触っていない）。

## 確かめていないこと
- サーバーの中継（paper/okb）での動作と 1 回の時間（利益の道の分、試算が 1 件あたり 0〜2 回増える）。
- 担保の道（route）の途中の通貨（例：USDG）の売り残しは契約では確かめていない（元の契約のまま。送る係の「閉じ込めの確認」が見る）。
- USDG の借入の例（証拠の取引 0xb754acf5…）の再現は今回していない（USDG → USDC は 1 段・同じプール 0xbb9a35f7）。
