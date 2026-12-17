# fb_hold_aavefork_gnosis（Fable、12-17 17:41 JST、新しい paper の単位。本番用の契約なし）

定期の bot 作り。実資金なし・送信なし・鍵なし。依頼（intents）は出さない。

## 仮説
Gnosis の Aave 型フォーク（プール 0xfb9b496519fca8473fba1af0850b6b8f476bfdb3）には、清算できる状態（healthFactor < 1）のまま 5 分以上残る借り手がいる。
相手は自己資金の USDC で返済し、担保をそのまま受け取っている（フラッシュ無し・スワップ無し）。同じ取引を 60 秒おきに試算すれば、先に見つかる回がある。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の aave_auto_gnosis_0xfb9b49、12-17 の 24 時間。私はこの作業場からチェーンを読めていない）
- 清算者の契約 0x10497611ee6524d75fc45e3739f472f83e282ad5（呼び出し先 0x781388759eacb9892f60d77d9a99c9be2f7f4ada・関数 0x710a9f68、送信者 0x5c5baf14d3f210e2cd1ff159ce74ce58d714fa01）。
- 証拠 0xbd46fe904b5fce22fb0cccd6c32c3916342e7cd5cbb5609cdd7cf03d52f0820f（ブロック 49818885）：1 取引で清算 2 回。返済 227 USDC で +22.70 ドル、40 USDC で +4.00 ドル。
  担保 0xd3dff217818b4f33eb38a243158fbed2bbb029d3、借入 USDC 0xddafbb505ad214d7b80b1f830fccc89b60fb7a83。どちらも 300 秒より後。
- 市場の行：清算 3 件・清算者 2 人・プラスの合計 26.70 ドル・遅くても取れた額 26.69 ドル（表で最大級）。
- ノート notes/earners/2026-12-17-gnosis-0x10497611.md。**u_earner_verify の plausible_evented に入っている**（サーバーが受領書で確かめた相手）。14:05 の調査の「次に作る」2 番。

## 測定方法
- プールの読み方・借り手集め・勝ち負けの付け方は fb_liq_aavefork_poly_15ec の写し（v2 型・v3 型の両方の並びを読む。単位どうしは import しない）。60 秒ごと。
- 試算：プールの liquidationCall(担保, 借入, 借り手, 返済額, false)（0x00a718a9）を仮の送り主から eth_call。仮の送り主には state override で借入の資産の残高とプールへの承認だけを置く。
- 受け取りは推定しない：同じ liquidationCall を Multicall3 から呼ぶ形（Multicall3 に残高と承認を置く）で、前後の残高の差（支払い・受け取り）を 1 回の eth_call の中で測る。
  担保そのものが引き出せなければ aToken で受け取る形も測り、その場合は model_only（atoken_only）として数えない。
- フォークのオラクル価格でドルにし、ガス代（eth_estimateGas × gasPrice、xDAI は 1 ドルと置く）を引く。受け取り ÷ 支払いが 1.5 を超えたら価格の読み違いとして数えない。
- est_net_usd に入れるのは元手 10 ドルまで。借入の全部を返す場合の額は full_hold_usd_now（観測）。
- **売れるかの線（12-17 17:45 の P59 に合わせた）**：プラスに数えるのは、受け取る担保が USDC・WXDAI・WETH・借入と同じ資産のときだけ。
  それ以外は fail_kind not_sellable で数えず、額だけ unsold_hold_usd_now に出す。fb_morpho_hold_* のような DEX の見積もりは入れていない
  （Gnosis の DEX のアドレスがリポジトリに無く、作り出さないため）。**相手の例の担保 0xd3dff217… はこの線の外なので、同じ形の機会は not_sellable に出る。**

## 弱いところ（正直に）
- **未確認**：プールが何のプロトコルか（RealT の RMM かもしれないが確かめていない）、v2 型か v3 型か、担保 0xd3dff217… が何のトークンか・売れるか・送金に制限があるか、
  USDC（0xddafbb50…）の残高の slot に override が効くか、Gnosis の中継が state override 付き eth_call を通すか。どれもサーバーの最初の回で
  fail_kind（market_config_bad・model_only）・evidence_assets_listed・recv_modes に出る。
- 純益は「担保をフォークのオラクル価格で持てる」前提（売値ではない）。担保が現物資産のトークンなら、売り先が無いかもしれない。持った後の値下がりは見ていない。
- 元手 10 ドルの返済が、プールの決まり（少額を残す清算の禁止など）で断られるかもしれない。そのときは revert_detail に出て、full の欄だけが残る。
- 本番には自己資金（相手は 1 回 267 USDC）と、持った担保の扱いの決めが要る（オーナーの判断）。atomic_revert ではないので機械の関門には出さない。
- anvil・solc がこの作業場に無く、EVM 上のテストは書いていない（ネットワークなしのテストだけ）。

## 前後で比べる指標
- 前の値：このプールを試算する単位は 0（positive_verified 0）。市場の表の「遅くても取れた額」26.69 ドル/24h・清算 3 件。
- 後で測る：not_sellable の数と unsold_hold_usd_now（売り先が分かれば取れる額）、positive_verified・est_net_usd（元手 10 ドルまで）、full_hold_usd_now ÷ full_capital_usd_now（相手の例は 10%）、recv_modes、race_cum、earner_seen。

## テスト
tests/test_fb_hold_aavefork_gnosis.py：ネットワークなしの 17 本が通る（本番と同じ宛先・関数・override は残高と承認だけ、Multicall3 経由の残高の差、元手の上限、
aToken でしか受け取れない担保、売り先を確かめていない担保、リバート、塵、ありえない上乗せ、市場が読めない、won/lost_race）。

## 結論
まだ無い（サーバーで動いてから）。not_sellable ばかりなら、担保 0xd3dff217… の売り先（DEX のプール）をサーバーの research レーンで確かめてから
LIQUID に足すか、止めるかを決める。market_config_bad・model_only ばかりなら止める。
