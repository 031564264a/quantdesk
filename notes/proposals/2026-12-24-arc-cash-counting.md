# 提案：Arc を本番に出すための「お金の数え方」（送る係の閉じ込めの確認）

2026-12-24 13:45 JST、earner-fable-pc（Fable 5.2）。**提案だけ。live/ai_live.py は変えていない**（送る直前の守りの数え方を変えるので、12-23 の WETH の包み・ほどきの直しと同じく、オーナーか判定役の判断がいる）。

## なぜ今か
Arc の単位が 2 本あり、どちらも契約は付いているが、送る係の表（CASH・NATIVE_CG）に arc が無いので 1 本も送られない。
- fb_liq_morpho_arc：13:27 の成績表で、健全度 1.008〜1.010 に 4 人・借金 計 約 159 万ドル（cirBTC が約 1% 下がると割れる）。
- fb_liq_aave4_arc（この回に作成）：入口の借金 約 442 万ドル。12-05 の清算 4 件を 1 つ前のブロックで再現すると 4/4 プラス・計 +74.67 USDC（未実現・相手が取った分）。
- どちらも速さ勝負（0.5〜1 秒）。本番に出た単位は毎ブロック動く（runner の Pace、notes/2026-12-24-0500-engine-fast.md）ので、出して初めて「間に合うか」を測れる。**取れる保証は無い。**

## 測ったこと（公開ノードの受領書。取引 0xa6094d43dca52b92ef2609df18086f33486956758423f6e4d57a3ce4466f9d49、ブロック 34681023）
Arc はガスの通貨が USDC。USDC の ERC20（0x3600000000000000000000000000000000000000、6 桁）が動くたびに、ログが 2 本ずつ出る：

| 順 | ログを出した番地 | 印 | から → へ | 量 |
|---|---|---|---|---|
| 1 | 0xfffffffffffffffffffffffffffffffffffffffe | Transfer | Morpho → 相手の契約 | 4677043650000000000000（18 桁） |
| 2 | 0x3600…0000 | Transfer | 同じ | 4677043650（6 桁） |

- この受領書の USDC の Transfer 5 本（借りる・返済・売った受け取り・返す・利益の受け渡し）は、5 本とも直前に 0xffff…fffe の同じ向き・ちょうど 10^12 倍の Transfer が付いていた。cirBTC の Transfer には付かない。
- ガス代（0.985 USDC）のログは出ない。
- いまの cash_delta は、表に無い 0xffff…fffe が自分に増えると「閉じ込めの恐れ」で断る。USDC だけを CASH に足すと、全部の取引が断られる。0xffff…fffe も足すと、同じお金を 2 回数える（利益が 2 倍に見える）。

## 提案する数え方
1. `CASH["arc"] = {USDC 0x3600…: "usd"}`、`NATIVE_CG["arc"] = "usd-coin"`（ガスの通貨 1 枚 ＝ 1 ドル。値段を外に聞かず 1.0 と決め打ちでもよい）。
2. cash_delta で、チェーンが arc のときだけ、番地 0xffff…fffe のログを**数えない**（ERC20 の USDC のログと同じお金の写しなので）。
   試しの実行が native の移動として出す印（NATIVE_PSEUDO）も arc では同じお金なので、ERC20 のログと重なる分は数えない。
3. 守りは弱めない：USDC 以外（cirBTC など）が自分に残れば今までどおり断る。読めなければ送らない。

## まだ確かめていないこと（決める前に要る）
- value 付きの送金（ERC20 を通さない native の移動）で、0xffff…fffe のログだけが出るのか、ERC20 のログも出るのか。いまの 2 本の契約は native を受け取らない・送らないので当面は関係しないが、数え方を決めるなら受領書 1 件で確かめる。
- サーバーの中継で、Arc の eth_simulateV1・debug_traceCall・eth_createAccessList のどれが通るか（requests/rpc で 3 回ずつ）。
- 試しの実行（eth_simulateV1 の traceTransfers）が、Arc で 0xffff…fffe と NATIVE_PSEUDO の両方を出すかどうか。
- owner（KMS の番地）に Arc の USDC（ガス代）が無い。入金はオーナーだけができる。ふだんのガスは 1 件 約 0.03 USDC（88 万ガス × 30 gwei）、競りの時は 1 USDC 前後。

## 測り方（入れた後）
- tests に、上の受領書のログ 25 本をそのまま入れ、相手の契約と受け取り口を「自分」とみなした cash_delta が +64.029948 ドル（2 倍の 128.06 でも、断りでもない）になることを足す。
- 本番：fb_liq_morpho_arc・fb_liq_aave4_arc の race_cum（won ÷（won＋lost））と、送った取引の receipt の受け取り。

## 13:45 追記：試しの実行で確かめた（tools/rpc_quick.py、公開ノード rpc.beamrpc.com、latest。Morpho の番地から KMS の番地へ動かす試しだけ。署名・送信なし）
| 試したこと | 結果 |
|---|---|
| eth_simulateV1（traceTransfers）で USDC の ERC20 を 1 枚 transfer | 通る。ログは 2 本：0xffff…fffe の Transfer 1000000000000000000（18 桁）→ 0x3600… の Transfer 1000000（6 桁）。native の印（0xeeee…）は出ない |
| eth_simulateV1 で value 1 枚（ERC20 を通さない） | 通る。ログは **0xffff…fffe の Transfer 1 本だけ**（ERC20 のログは出ない。0xeeee… も出ない） |
| debug_traceCall（callTracer） | この公開ノードでは 400 で断られる（サーバーの中継では未確認） |
| eth_createAccessList | 通る |
| KMS の番地の残高（native・ERC20 の balanceOf） | どちらも 0 |

- 上の「まだ確かめていないこと」の 1 つ目と 3 つ目はこれで分かった：**0xffff…fffe のログが、ERC20 経由でも value でも、USDC（＝ガスの通貨）の動き全部を 1 回ずつ写している。**
- だから数え方は、提案 2 を次のように直すのが筋：**arc では 0xffff…fffe のログだけを「18 桁・1 枚 1 ドル」のお金として数え、0x3600… の ERC20 のログは数えない（閉じ込めにも数えない）。** こうすれば value の受け取り・支払いも漏れず、2 回数えることも無い。
- サーバーの中継での同じ確かめは依頼済み（requests/rpc/earner-fable-20261224-1342-sendcheck-arc）。debug_traceCall しか通らない場合は、callTracer の value から作る native の印（NATIVE_PSEUDO）と 0xffff…fffe のログが重なるので、arc では NATIVE_PSEUDO を足さない、も要る。

## 13:58 追記：サーバーの中継でも同じ（答え earner-fable-20261224-1342-sendcheck-arc、13:42 JST、research レーン）
- eth_simulateV1（traceTransfers）：4 回中 4 回通った。ログは公開ノードと同じ（ERC20 の移動は 0xffff…fffe と 0x3600… の 2 本、value の移動は 0xffff…fffe の 1 本だけ。0xeeee… は出ない）。
- debug_traceCall：4 回とも「Request method filtered」（使えない）。eth_createAccessList：通った（3 番地）。
- KMS の番地の Arc の残高：native も ERC20 も 0。
- つまり「まだ確かめていないこと」は全部うまった：**arc は eth_simulateV1 の道だけで確かめられ、数えるのは 0xffff…fffe の 1 本だけにすればよい**（debug_traceCall の道は来ないので、NATIVE_PSEUDO との重なりは起きない）。残るのは、数え方を入れる判断と、ガス代の入金（オーナー）。
- 単位の今：fb_liq_aave4_arc は 13:5x の成績表で 27 回・errors 0・1 回 2.6 秒・reserves 4・借り手 14 人（借金 84,670 ドル。種を入れる前の版）・さかのぼり中。

## 入れた（12-24、オーナー決定「Arc のお金の数え方の提案を送る係に入れますか → はい」）
- live/ai_live.py：`NATIVE_MIRROR["arc"] = (0xffff…fffe, 0x3600…)`、`CASH["arc"] = {USDC: "usd"}`、`NATIVE_CG["arc"] = "usd-coin"`。数えるのは `_net_usd` の 1 か所：
  arc では ERC20 の USDC の分を外し、写し（残高で見る方法では native の増減）だけを native 1 本（18 桁）として数える。写しと native の印の両方に出たら「数えられない」で送らない。
- 前 → 後（同じ受領書 0xa6094d43… の Transfer 12 本。相手の受け取り口を自分とみなす）：前は「arc は CASH に無い」で全部断り（USDC だけ足すと「閉じ込めの恐れ：0xffff…fffe が残る」、両方足すと 128.06）。後は +64.029948 ドル、ガス 0.985 を引いて +63.04 で「送ってよい」。
- 守りが弱くなっていないことのテスト（tests/test_arc_cash_counting_1224.py、9 本）：cirBTC が残れば「閉じ込め」・写しが無ければ利益 0 で送らない・値段が取れなければ送らない・写しと native が両方出れば送らない・ほかのチェーンは今までどおり（写しの番地が Base に出れば知らないトークンとして断る）。
- **まだ本物の送信では確かめていない。** 送られるには、判定役の審査（fb_liq_morpho_arc・fb_liq_aave4_arc）と、KMS の番地への Arc の USDC（ガス代、オーナーだけ）が要る。最初の 1 本の receipt で、受け取りが試算と合うかを見る。
- テスト：tests/ を 9 組。2 本が落ちた（test_runner_fast_1223 の引き継ぎ＝一時ファイルの置き換えが WinError 5、test_rpc_requests_parallel_1224 の並行の数）。どちらも時間・PC の混み具合に左右されるテストで、単独で流し直すと 8 本とも通った。
