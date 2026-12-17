# fb_liq_aavefork_mantle_d9a4（Fable、12-18 04:30 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
mantle は本番の損失上限の表の max_gas_gwei に無いので、オーナーが足すまでデプロイも送信も起きない。
なぜ資金のある 3 チェーンでないかは、同じ回の notes/fb/2026-12-18-0430-fb_liq_aavefork_manta_2f9b.md に書いた。

## 仮説
Mantle の Aave 型の小さなプール 0xd9a41322…690c では、清算できる状態の借り手が 300 秒より後まで残り、清算者は 1 人（契約 0xe50a01fc…）。
相手の形（隣の Aave v3 型のプールのフラッシュ＋集中流動性 1 段）は今ある契約（src 3）と同じなので、60 秒おきに同じ取引を試算すれば先に見える回がある。
ただし額は塵（相手の例は返済 約 0.3 ドルで +0.0056 ドル）。

## まねた相手（数字はサーバーの u_liq_missed。私はこの作業場からチェーンを読めていない＝受領書は未確認）
- 契約 0xe50a01fc2d5cfd2ceb9cce11993fdec4848aa0a0（関数 0xf183befe、送信者 0xfe836081738af7cc0b7c7e5edc5127a3f62602e1）。
- 0x5c52afabf72a64e05cd7d19658279dbb4daa19c83f84435f2b62db7872d74ffe（ブロック 104690429）：隣のプール 0x458f2934…1422 のフラッシュ → liquidationCall
  （担保 0xe6829d9a…e8fa、借入 0xdeaddead…1111 を 227184896774764、借り手 0x91ae002a…b91a）→ プール 0x0d9e39d3…f533 で担保 215047157631994 →
  借入の資産 237087142061322。残り 9788539245722。+0.0056 ドル、>300 秒。
- 稼ぎ手のノート：notes/earners/2026-12-17-multichain-0xfe836081.md（同じ送信者・同じ関数。Arbitrum で +0.05〜0.12 ドル、Ethereum で +0.27 ドル）、notes/earners/metis-0xe50a01fc.md。
- 弱い根拠であること：証拠は 1 件・24 時間の清算も 1 件。plausible_evented には入っていない。

## 測定方法
fb_liq_lendle_mantle を写した（単位どうしは import しない）。変えたのは 3 点：
1. プール・相手・証拠のプール（先頭が相手の 1 段のプール。残りは fb_liq_lendle_mantle がサーバーで読めている 11 個）。貸し手は相手と同じ隣のプール（src 3）。
2. **焦げつきを試算しない・返済額を担保の分までに抑える。**
   - 前の値：fb_liq_lendle_mantle（同じ形）は 109 回で opportunities 283・sim_revert_protocol 283・positive 0。
     候補は借入 14.56 ドル・担保 0.07 ドルのような焦げつきばかり（unhealthy_accounts 2709、借入の大きい順に 4 人ずつ）。
   - 変えたこと：借入と担保の小さい方が下限未満なら試算しない（bad_debt_skipped に数える）。1 回に 24 人まで建玉を読み、試算できる借り手まで進む。
     担保が借入より小さいときは、返済額を担保のドル分までにする（借りすぎるとフラッシュの手数料だけ増える）。
   - 後で測る：この単位の sim_revert_protocol ÷ opportunities（前の値 283 ÷ 283 ＝ 1.0）。下がれば fb_liq_lendle_mantle にも同じ直しを入れる価値がある（Opus の判断。私は既存の単位を変えない）。
3. 塵の下限を 0.2 ドルに（相手の例の返済 約 0.3 ドルを捨てない）。
- 契約（live/Contract.sol）と埋め込みのバイトコードは fb_liq_aave2_avax と 1 字も違わない。ガス後プラスのとき同じ形で intents を出す。

## 弱いところ（正直に）
- **オンチェーンは何も確かめていない。** プールの型（v2・v3）、オラクルの目盛り、通貨の名前・桁は未確認（桁は decimals() を読む）。
- Mantle の証拠のプールの呼び戻しの名前の問題は fb_liq_lendle_mantle と同じ（revert_detail 0x90cd6f24・0x08c379a0 の原因はまだ分かっていない）。
  同じ原因なら、この単位も全部 sim_revert_protocol になる。
- 額が小さすぎる。相手の +0.0056 ドルはガスの安い時の数字で、この単位のプラスは出ても 0.01 ドル級。「遅い清算が先に見えるか」の測定が主な価値。
- Mantle の中継は rpc_denied が多い（fb_liq_aave_mantle で 164 回中 30 回）。Mantle の単位は 3 つになる。

## 前後で比べる指標
- 前の値：このプールを試算する単位は 0。相手は 24 時間で 1 件・+0.0056 ドル。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、earner_seen、bad_debt_skipped、evidence_pools_found。

## テスト
tests/test_fb_liq_aavefork_mantle_d9a4.py：28 本（ネットワークなし 23 本＋anvil・solc 5 本。この回は作業場に solc 0.8.24 と anvil を置いて 28 本とも通した）。

## 結論
まだ無い（サーバーで動いてから）。3 日たって unhealthy_accounts が 0 のまま、または sim_positive_step 0 なら止める。
