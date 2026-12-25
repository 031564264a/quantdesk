# fb_redeem_musd_mezo：Mezo の MUSD を買って償還する裁定（清算以外・元手なし。2026-12-25 15:00 JST、earner-fable-pc）

**本番の純益は増えていない（paper の単位。いまは差が開いていない）。**

## 仮説
調査役が数えた Mezo の償還（earners/mezo-2781f296：14 日で 40 件、買って償還する 4 者の手取り 約 52.7 ドル）は、元手なしの 1 取引で写せる。
いちばん稼ぐ 0x2781f296 は自分の BTC で買うが、0x109b455f はプールの swap の呼び返しの中で償還していて、元手が要らない。

## 作る前のふるい
| | 数字 | 結果 |
|---|---|---|
| (a) 勝者の手残り（直近 14 日、ガスの後） | 4 者で 約 52.7 ドル（うち 0x2781f296 が 51.8） | 通る（50 ドルの線をわずかに超えるだけ） |
| (b) 元手が要らない | 0x109b455f の追跡：swap（MUSD を先に受け取る）→ 呼び返しで償還 → BTC で払う | 通る |
| (c) 今も続いている | 14 日で 37 件、最後はブロック 14,122,531（12-25） | 通る |

## 測定（tools/rpc_quick.py、Mezo の公開ノード rpc-internal.mezo.org）
- 相手の形：0x31013e1c8f172cb57307509c660c256cc833fa8e861547e9296c60b0ca649c0f を debug_traceTransaction（callTracer）で読んだ。
  プール 0x9cbc1537…（BTC／MUSD の集中流動性、手数料 0.3%）.swap → uniswapV3SwapCallback の中で PriceFeed 0xc5ac5a88….fetchPrice、
  HintHelpers 0xd267b3be….getRedemptionHints、SortedTroves 0x8c5db4c6….getPrev、TroveManager.redeemCollateral（0x3db23605）→ native の BTC が届く → 0x7b7c…0000 の transfer でプールに払う。
- **同じ取引の再現**（live/Contract.sol の実行後バイトコードを state override で置き、過去のブロックの終わりの状態で eth_call。ガスの前）：

| ブロック（相手が取る 1 つ前） | 量（MUSD） | この契約の利益（BTC） | 相手の実際 |
|---|---|---|---|
| 14,122,530 | 35.04 | 0.000001310806689964 | 0x109b455f の戻り値 0x131322ac8ac ＝ 同じ（1 wei まで） |
| 13,985,601 | 998.757 | 0.000685922570543041（約 33 ドル） | 0x2781f296 が +0.00068338（自分の BTC で買う形） |
| 13,985,601 | 300 | 0.000259995013261733 | — |

- ガス：eth_estimateGas 617,264（相手は 650,000）。gasPrice 1,462,500 wei → 1 回 約 0.0000009 BTC（約 0.045 ドル）。
- いま（12-25 14:57 JST）：プールは BTC 1 枚 49,919 MUSD、係の値段 49,646 ドル → MUSD は約 0.9945 ドル、edge は −50 bps（開くのは約 0.9895 ドルより下）。プールの中身は 0.0577 BTC と 4,434 MUSD。
- **落とし穴**：いまの末尾の Trove（0xa7f5dc59…）は負債 2,001.0 MUSD で、預かり 200 を引いた 1,801 から最小 1,800 までの余地が 約 1 MUSD。5・25・100・300・1,000 MUSD の試算は
  全部「TroveManager: Unable to redeem any amount」で取り消し。HintHelpers の truncated はこの上限を見ない（100 と聞けば 100 と答える）ので、量は単位が Trove を読んで決める（fit）。
- 送る前の閉じ込めの確認：Mezo の公開ノードで eth_simulateV1（state override つき）は通った。debug_traceCall と eth_createAccessList は HTTP 500。中継経由は未確認。

## 作ったもの
- bots/fb_redeem_musd_mezo（unit.py・manifest・live/Contract.sol＝MezoRedeemArb・live.yaml・contracts/test/Mocks.sol）と tests/test_fb_redeem_musd_mezo.py（12 本通る。
  偽のプールと TroveManager で、利益の額・プールへの払い・owner 以外・なりすましの呼び返し・払いの上限・余地を超える量・MUSD が残る・利益不足の取り消しを確かめた）。
- 共有の実行契約は使えない：償還は native の BTC を契約に送るが、Executor.sol に受け口（receive）が無い。自分の契約にした。
- 前 → 後：Mezo を見る単位 0 → 1。試算のプラスはまだ 0（差が開いていない）。

## 結論と正直な見込み
- 契約の形は本物の状態で確かめた。**稼げるかは未確認**：窓は 1〜2 ブロック（約 4〜8 秒）で 2〜3 者が来る。30 秒おきの paper では多くを見逃す見込みで、race_cum（won／lost）で測る。
- 市場全体が 14 日 約 50 ドルなので、全部取れても 1 日 約 3.8 ドル。デプロイ代の採算（30 日）は判定役が決める。
- **本番に出すには決めることが 3 つ**（この単位では触っていない）：① live/ai_live.py の CASH・NATIVE_CG に mezo を足すか（BTC は native と ERC20 の 0x7b7c…0000 に同じ残高が見える。
  Arc の USDC と同じ二重の見え方で、数え方の決まりが要る）、② Mezo のガス代の BTC（入金はオーナーだけ）、③ Mezo の BTC を外へ出す橋（未確認）。

## 次の回の最初に見るもの
成績表の fb_redeem_musd_mezo：edge_bps・best_edge_bps・race_cum、errors（中継が mezo を通すか）。sim_revert_protocol が出たら candidates の result を読む。

## 15:15 の追加：この市場は残りが小さい（期待を下げる）
push の後に Trove を下から読んだ（公開 RPC、係の値段 49,731.7 ドル）。**この TroveManager に残る Trove は 2 つだけ**（SortedTroves.getSize＝2、getTroveOwnersCount＝2）。
全体の負債 5,136.6 MUSD・担保 0.2730 BTC（MUSD の発行の総量は 18,967,795。残りがどこで作られたかは未確認）。

| Trove | 健全度 | 担保（BTC） | 負債（MUSD） | 一部だけ償還できる余地 |
|---|---|---|---|---|
| 0xa7f5dc5955a599524a28dff21389d88c49dbf738（末尾） | 115.94% | 0.04665 | 2,001.0 | 約 1 |
| 0x593c427d8c7bf5c555ed41cd7cb7cce8c9f15bb5 | 359.05% | 0.22638 | 3,135.6 | 約 1,135 |

- 償還できるのは、あと合計 約 2,936 MUSD（末尾を丸ごと 1,801 ＋ 次の一部 1,135）。差が 1% 開いても、**この単位が一生で取れるのは最大 約 30 ドル**（新しい Trove が開かない限り）。
  本番に出す値打ちは無い見込み。paper は race_cum を数日見て、機会が無ければ止める（判定役へ：この数字で demote してよい）。
- 次の償還は 1,801 MUSD 以上の大口でしか通らない（末尾の余地が 1 MUSD のため）。小口の相手（0x109b455f）の償還が 14,122,531 を最後に通らなくなっているはず（未確認）。

## 15:15 の追加：同じ場所の別の候補＝末尾の Trove の清算を呼ぶ報酬（一度きり。単位はまだ作っていない）
- 待っている出来事を名指しできる：**係の BTC の値段が 約 47,183 ドル（いまから −5.1%）を割ると、末尾の Trove（健全度 110% 未満）をだれでも清算できる。**
- 試算（eth_simulateV1。PriceFeed 0xc5ac5a88… の中身を「46,000 ドルを返すだけ」に置き換えた仮の状態で、仮の送り主から TroveManager.liquidate(0xa7f5dc59…) を呼ぶ）：
  成功。**呼んだ人に MUSD 200.0（預かり）と BTC 0.000233255（担保の 0.5%）が届く** ＝ 約 199 ＋ 10.7 ＝ 約 210 ドル。元手なし・借り入れなし。
  負債 2,001.02 MUSD は安定プール（0x73245eff…）が焼き、担保 0.04642 BTC は安定プールへ。gasUsed の表示は 3,000,000（上限いっぱいの見え方で、実際の量は未確認）。
- 閉じ込めの決まり：受け取る 200 MUSD は CASH でないので、同じ取引でプール（0x9cbc1537…、BTC 0.0577 枚）で BTC に売る契約が要る。
- 不確かな所：値下がりの前に、持ち主が返す・だれかが丸ごと償還する（1,801 MUSD）と消える。12-05 の値下がりの日は清算 0 件（直近 約 6 日も 0 件。相手の実例は無い）。
  まねる型は fb_keeper_*（Liquity 型の清算を呼ぶ報酬。nerite・quill・felix と同じ）。Mezo で送れるかは上の「決めること 3 つ」と同じ。
- 次の回：fb_keeper_musd_mezo を作る（liquidate → MUSD を全部 BTC に売る → 利益が minProfit 未満なら取り消し。「期待」の 4 行と `一度きり：はい`）。名札は消してある。
