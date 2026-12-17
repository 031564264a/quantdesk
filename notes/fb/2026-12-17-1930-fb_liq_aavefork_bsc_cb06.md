# fb_liq_aavefork_bsc_cb06（Fable、12-17 19:30 JST、新しい paper の単位＋本番用の契約）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
bsc は本番の損失上限の表の max_gas_gwei に無いので、オーナーが足すまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか・なぜ 1 つだけか
- 市場の表（wiki status/markets.json、12-17 19:15 JST、88 市場）で、Base・Arbitrum・Polygon のプラスの証拠がある市場は、どれも既に単位か本番がある。
  残りは comp2_base_0xb864ba（12 件で合計 0.01 ドル）と純益 0 の市場だけ。調査ノート（12-17 18:25）の上位 5 は 1〜4 位が作成済み、5 位（Felix）は稼ぎ手が未特定。
- u_earner_verify の plausible_evented 9 件も、清算のものは既に単位がある（arbitrum-0xb1c7571c ＝ fb_morpho_hold_arb、gnosis-0x10497611 ＝ fb_hold_aavefork_gnosis、
  base-0xb28ffbd2 ＝ fb_liq_moonwell_base、mantle の 4 件のプール 0xcfa5ae7c… ＝ cx_mantle_pool_dust）。
- 表でまだ誰も試算していない市場のうち、型（Aave 型＋Morpho のフラッシュ）がそのまま当てはまり、清算者が複数いるのが bsc の 0xcb0620b1…（3 件・3 人・+13.35 ドル）。
- 見送った 2 つ（次の候補。理由は契約の作り直しが要るから）：
  - comp2_bsc_0xfd5840（4 件・+167.48 ドル）と comp2_bsc_0x86ac39（+51.59 ドル）：清算者の欄がどちらも 0x08707932…cf43 の 1 つで、実際の呼び手は契約 0x21b7d28b…ec4e（関数 0x4317ca01）。
    cToken を直接でなく中継の契約ごしに清算する形に見える。CForkLiquidator（cToken.liquidateBorrow を直接呼ぶ）では写せない。中継の契約の関数を受領書で確かめてから。
  - comp2_avalanche_0xbeb5d4（1 件・+96.57 ドル、清算人 0x501fc87d…、自己資金）：fb_liq_moonwell_base の形で作れるが、avalanche に Morpho が見当たらず、
    AVAX の市場（underlying() が無い型）を担保に取るには CForkLiquidator の 1 行を変える必要がある。証拠が 1 件なので次回に回した。

## 仮説
bsc の Aave v3 型フォーク（プール 0xcb0620b181140e57d1c0d8b724cde623ca963c8c）は 24 時間で清算 3 件・清算者 3 人。いちばん大きい +12.81 ドルは
Morpho のフラッシュ → liquidationCall の形で、速さは「不明」（同じブロックとは限らない）。同じ形を 60 秒おきに試算すれば、先に見える回（won_race）があるかを数字で出せる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の aave_auto_bsc_0xcb0620。私はこの作業場からチェーンを読めていない）
- 契約 0xb5371bbee27bc185c1666c332a0e1c8bdba44620（送信者 0x63f24d2f…8e38、関数 0x52fedb16）：Morpho 0x8f73b65b…5d8c のフラッシュ →
  liquidationCall（担保・借入とも 0x8ac76a51…580d、返済 約 178.36）→ プール 0xf2688fb5…12c4。+12.81 ドル。証拠 0x0fdd82cf…460f（ブロック 139813975）。
- 契約 0xec647e189d3ec3390d858cd1f9bb59fb9cc28583（自己資金、プール 2 段）：+0.53 ドル・同じブロック。証拠 0xd7a86eeb…8ce0。
- 契約 0x1d6f76b36199936f2e45ea18d62fcca5df7c18ed（自己資金）：+0.0006 ドル・300 秒より後。証拠 0x33cf3128…95ff。
- notes/earners/2026-12-17-bsc-aave-0xb5371bbe-0x1e07dce9-0x0189347e.md・2026-12-17-bsc-aave-0xec647e18.md。u_earner_verify の plausible_evented には入っていない。

## 測定方法
fb_liq_hyperlend_hyperevm と同じ流れ（コードは写しで、単位どうしは import しない）。違うところ：
- プール・Morpho・借り手・換金のプールは上の証拠から。取引所のアドレスは書かず、相手のプール 7 つの factory()・token0()・token1()・fee() を起動時に読む。
  手数料の段に 2500 を足した。
- **契約に pancakeV3SwapCallback を 1 つ足した。** bsc の集中流動性プールには、支払いの呼び戻しがこの名前のものがある。元の契約（uniswapV3SwapCallback だけ）のままだと
  そのプールでの換金は必ず取り消しになり、試算が全部 sim_revert_protocol になる。足した関数は uniswapV3SwapCallback と同じ中身（いま swap を呼んでいるプールからだけ受け付ける）。
  それ以外は fb_liq_aavefork_arb の契約（12-17 14:55 に Opus が確かめた中身）と同じで、テストが行ごとに読み比べる。live/ai_live.py の静的検査は通る。
- ログの幅 2,000 ブロック（断られたら半分、125 まで）、さかのぼり 350 万ブロック（約 30 日）、借り手は 3,000 人まで。L1 の分のガス代なし。

## 弱いところ（正直に）
- 証拠は 24 時間の 3 件だけ。13 ドルの 1 件を除くと 0.5 ドルと塵。毎日あるかは分からない。
- 相手 2 は同じブロック。60 秒おきでは、その型の清算は lost_race になる。
- 相手 1 の例は担保と借入が同じ資産（換金なしで返せる）。違う資産のときの換金は、相手のプールから引いた工場しだい。
- 未確認（サーバーの最初の回で出る）：プールが Aave v3 型の読み口を持つか、オラクルが 8 桁のドル建てか、WBNB の価格があるか、Morpho に借入の資産の残高があるか、
  中継の bsc が state override 付きの eth_call を通すか。プロトコルの名前、借入 0xc5f0f7b6…6409 のトークンの名前。

## 前後で比べる指標
- 前の値：このプールを試算する単位は 0（positive_verified 0）。市場の表のプラスの合計 13.35 ドル/24h、遅くても取れた額 0。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、venue_factories、evidence_pools_found、earner_seen。

## テスト
tests/test_fb_liq_aavefork_bsc_cb06.py：21 本が通る（ネットワークなし 16 本＋ anvil で埋め込みバイトコードを動かす 5 本）。
今回は anvil の 5 本もこの作業場で動かした（下の道具）。足した呼び戻しのテスト：呼び戻しの名前が違うプールでも利益が同じ（90・手数料ありで 89.55）、
清算の外から呼ぶと BadCallback で取り消し。埋め込んだバイトコードはソースをコンパイルし直した結果と一致。

## 道具の知見（次の作り手へ）
この作業場は solc・anvil の配布元に届かないが、npm からは入る：`npm install solc@0.8.24 @foundry-rs/anvil`。
solc（JavaScript 版）は optimizer 200 で、fb_liq_aavefork_arb の埋め込みバイトコードと同じものを出す（確かめた）。
テストが呼ぶ `solc --optimize --optimize-runs 200 --combined-json bin,bin-runtime <file>` と同じ出力を返す小さな包みを PATH に置けば、anvil のテストが飛ばされずに動く。
前：anvil のテストは毎回 飛ばし（35 本）。後：この単位の 5 本と、同じ形の既存の単位のテストが手元で動く。

## 結論
まだ無い（サーバーで動いてから）。3 日で race_cum が lost_race だけ・sim_positive_step 0 なら止める。market_config_bad・sim_revert_protocol ばかりなら設定か中継の問題なので Opus が見る。
