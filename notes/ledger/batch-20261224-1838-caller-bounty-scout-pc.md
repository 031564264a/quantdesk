# 呼んだ人に払われる報酬を、イベントでなく状態から探す（2026-12-24 18:22〜18:35 JST、scout-pc）

仮説：harvest・compound・rebase の報酬はこれまで「起きたイベント」から探していた。だれも呼ばなくなった古い場所には、溜まったままの報酬が残っているかもしれない（12-24 オーナー指示の「競争の無い古い場所」）。

## 測り方（道具 2 つ。読むだけ・何も送らない）
- tools/scout_batch_bounty_views.py：調査の表の全番地 15,439 個（118 チェーン）に、報酬の額を答える関数 57 個（calculateHarvestCakeRewards・callReward・bounty・callIncentive など）を当てた。読めたのは 14,655 個。読めないのは robinhood 608（証明書）・aurora 47・pharos 42・smartbch 39 ほか。
- tools/scout_batch_bounty_calls.py：同じ番地で keeper の入口 37 個（harvest・compound・rebase・distribute など、引数なし）を試しに呼び、**呼んだ人の残高が増えたか**を見た。答えの形は 21 チェーンで totalSupply()・owner() を使って確かめた。
- 見えないもの：引数の要る入口（pid など）、tx.origin と送り主が同じことを求める契約、調査の表に番地の無い金庫（工場の先の 1 本ずつ）、答えの通貨が主な通貨でも契約の token()・want() などでもないもの。

## 出たもの（呼んだ人が増えたのは 7 契約だけ）
| チェーン | 契約 | 入口 | 今呼ぶと増える額 | ガス | 判定 |
|---|---|---|---|---|---|
| ethereum | Llama Airforce の Union（ucvxCRV）0xde2bef0a01845257b4aef2a2eaa48f6eaeafa8b7（取り分 0.05%） | harvest() | 0.818 cvxCRV | 約 66 万（受領書） | まねない（下） |
| ethereum | 同じ古い版 0x4ebad8dbd4edbd74db0278714fbd67ebc76b89b7（取り分 1%） | harvest() | 0.036 cvxCRV | 約 76〜111 万（受領書） | まねない（下） |
| base | Baklava の自動の積み直し 0x37f716f6…・0x49af8caf…・0x83b2d994… | compound() | 0.0000001〜0.0000005 WETH | 約 54〜72 万 | ガスより小さい（ガスの値段 0.005 gwei と置いて 約 0.000003 ETH） |
| bsc | xWIN の預け口 0xa4ae0dcc89af9855946c0b2ad4a10ff27125a9fc（取り分 0.25%） | harvest() | 1.235 XWIN | 約 33 万 | まねない：XWIN は PancakeSwap で 0.0000241 BNB（1 回 約 0.00003 BNB）。最後の harvest は同じ日の 07:52 |
| optimism | ITP の預け口 0x569d92f0c94c04c74c2f3237983281875d9e2247 | harvest() | 0.00063 ITP | 約 77 万 | 端数 |

額を答える関数だけが当たったもの：
- Liquis（ethereum、Bunni v1 の上乗せ、0x631e5824…、取り分 1%）：earmarkRewards を 38 プール全部で試し、26 が通るが、呼んだ人が受け取る額は LIT・oLIT・WETH とも 0、ガスは 150 万〜680 万。取れない。
- Union の cvxFXS（0x3a886455…・0xf964b0e3…）・cvxPRISMA（0x9bfd08d7…）：harvest() は通るが増える額 0。auraBAL（0x8c4eb0fc…）は許可制（permissioned）。
- MacaronSwap の預け口 4 つ（bsc）：契約からの呼び出しを断る。最後の harvest は 2022〜2023 年で、プールの配布は 0。
- Aura の L2 の 6 チェーン（0x98ef32ed…）と ethereum（0xa57b8d98…）は isShutdown が 1（前の判定のまま）。
- Arc の Load（0x2b440c9b…、callerReward 0.002822 USDC）は TVL 109 ドル。B.Protocol・Vector・FuFuture・Ennead は率や固定額だけで、溜まった額は読んでいない（未確認）。

## Union（ucvxCRV）の harvest の取り手（eth_getLogs、ブロック 26,560,000〜26,699,331 ＝ 約 19 日、31 件）
- 0xde2bef0a は 28 件。25 件は 0xa88e98bbd2af6ddd642407cb5455f956f0c553f0（関数 0x2d000000、約 10〜20 時間おき）、2 件が 0xe08d97e1…、1 件が 0xbc6dbe2c…。0x4ebad8db は 3 件（0x559cedf0…・0xfc5223cc…・0xe08d97e1…）。
- 受領書：0xd28eaf5fbf09f53568a9ef177cbe758ed66fdc59cc4760df245c9319f1eab020 は +1.555 cvxCRV・ガス 0.0000586 ETH。0xcb270bee22e53ff8b1c0e2f15712edcb98a8b0f0ad6fe6f1d60aebef5bf1014d は +0.885 cvxCRV・ガス 0.0000331 ETH。
- cvxCRV の値段は、0x4cf0940ff475b5aadaf809f19da9e5974813d218696a324d62c33f701eeb82a8 で 1.58 枚（金庫の 1%）が 0.0000629 ETH になったので、1 枚 約 0.00004 ETH。
- 差し引き：1.555 枚 ＝ 約 0.000062 ETH に対してガス 0.0000586 ETH、0.885 枚 ＝ 約 0.000035 ETH に対して 0.0000331 ETH。**残りは 1 回 約 0.000002〜0.000004 ETH（1 セント未満）**。0x0aa041f8d6380f71bf6de9cbffe7a881ae43f075a28d8a3ced083d7c6b5ed464 も +0.000111 ETH・ガス 0.0000993 ETH。相手は「報酬がガスに届いた瞬間」に呼んでいる。
- 追記 18:55：直近 14 日の 24 件のうち 14 件の受領書を読んだ。harvest だけの 10 件（1 取引 63 万〜66 万ガス）は合計 +10.55 cvxCRV（1 枚 0.0000398 ETH で 約 0.00042 ETH）に対してガス 0.00039 ETH、**残りは 10 件で 約 0.00003 ETH**。ほかの 4 件は同じ取引で別の報酬（CRV・wstETH・crvUSD など）も受け取り、分けて数えていない。cvxCRV の値段は 1 回の売りからの見積もり。

## 結論
溜まったままの報酬は、この番地の範囲には無かった。動いているものは、報酬がガス代と同じになった所で取られている。作る候補 0。
