# 判定 2026-12-22 23:55 JST（Opus・paper 判定役、PC）

前回は 12-22 23:00。数字は wiki 23:30 版（runner_ds updated 1797949813・runner 1797949821）、前の値は wiki 22:30 版。research: 1 の単位は判定しない。

**promote 2・demote 1・fix 2・ほかは wait。** 確かめたプラス（positive_verified）が増えたのは fb_peg_frxusd_eth（0 → 1）と fb_arb_tcrow_polygon（0 → 1）。本番の点検は ok（problems 0）。

## promote（契約を最後まで読み、live/ai_reviewed.json に載せた）

どちらもサーバーの paper のプラスはまだ 0 回。12-19 22:50 と 12-22 19:50 のオーナー指示（確かめた契約は paper のプラスを待たずに載せてよい）による。デプロイと送信は live/ai_live.py が行う。

| 単位 | 確かめたこと | 根拠 | 注意 |
|---|---|---|---|
| fb_liq_silo1_all_arb（Arbitrum の Silo v1） | owner だけが呼べる、コールバックは清算中の silo といま呼んでいるプールだけ、利益不足と途中の通貨の残りは取り消し、利益は同じ取引で owner へ、delegatecall なし | 作り手の記録：相手の 1 つ前のブロックで +320.37 USDC.e（相手 +319.93） | 30 日で 11 件、受領書を読んだ 5 件で約 440 ドル。うち 1 件が 7 割。2 秒未満で取られるものがある |
| fb_liq_morpho_kaia（Kaia の Morpho） | Base の本番の契約との差は pancakeV3SwapCallback の追加だけ（diff で確認）。中身と呼び元の確かめは同じ | 作り手の記録：清算の 1 つ前のブロックで 328.35・106.11・301.79 USDT（相手と同額） | サーバーの成績はまだ無い。Kaia のガス代（KAIA）が無ければ deposit_needed で止まる |

- 関門（CALLBACKS）に siloLiquidationCallback を足した。silo が必ず呼び返す名前で変えられない。呼び元の確かめを外した契約は今までどおり止まる（テストで確認）。
- 再現の数字は作り手のノートの値で、この回では動かし直していない。

## demote（DISABLED を作った）

fb_arb_tcrow_polygon（Polygon の CROWD の差）：本番の送信 1 回が取り消しで、受領書の損益の合計は −0.0114 ドル（デプロイ代は別）。役の決まり「損益の合計がマイナスになった単位は止める」による。
- 原因は順番負け。同じブロックの 3 つ前で別の取り手が +1.018 WPOL を取った（notes/fb/2026-12-22-2226 の 23:15 追記）。依頼は初めてのデプロイを待っていて 60.6 秒前のものだった。契約の誤りではない。
- 作り手の目安は「あと 3 回取り消しなら止める」で、役の決まりと食い違う。決まりのほうに従った。戻すなら bots/fb_arb_tcrow_polygon/DISABLED を消す。契約はデプロイ済み。

## fix（直した 2 単位）

### 1. fb_liq_aave2_eth：まとめ読みが out of gas で回ごと落ちていた
- 測定：runs 1,523 → 1,643（120 回）で errors 113 → 159（46 回）。last_error は out of gas。errors 46 回の全部がこれかは未確認（種類は rpc_denied とだけ数えている）。
- 直し：out of gas のときだけ半分に割ってやり直す（fb_liq_aave2_poly_3f4a と同じ）。テストを 1 本足した。
- 前回の直し（担保がほぼ 0 の借り手を飛ばす）の後：opportunities 116 → 121。直しが入る前の分を含むので、止まったかは次の回に見る。
- 次に比べる数字：120 回あたりの errors 46 と、sec 9.41。

### 2. fb_liq_tectonic_cro：換金できるお金の表に cro を足した
- 依頼 judge-20261222-2300-cro-cash の答え：USDC 6 桁・WCRO 18・USDT 6・WETH 18・DAI 18（symbol も一致）。CASH と LLAMA_CHAIN（cro → cronos）に足した。P134（fb_liq_tectonic_cro の行）を閉じる。
- これで、プラスが 1 回出れば送れる形になった。まだ載せていない（取れるのは 1 ブロックだけ）。DefiLlama が cronos の名前で WCRO を返すかは未確認。返さなければ送らない側に倒れる。

## fb_peg_frxusd_eth：プラスが 1 回出たが、live/ は付けていない（wait）
決まりは「1 回プラスが出たらその回のうちに本番の準備を終える」。**この回では終えていない。** 理由は、今の送る係では送れない額だから。
- プラスは純益 0.1128 ドル（redeem_frax、ブロック 26686418、3 ブロック続いた）。race_cum は won 2・lost 6・unknown 10。
- 送る係はガスの量を 1.2 倍、値段を基本手数料の 2 倍で見積もり、受け取りがそれを超えるときだけ送る。つまり単位の見積もりの約 2.4 倍のガス代を引く。
- 記録にあるいちばん良い再現（26686456 の 1 つ前）で計算：受け取り 1.05 ドル、ガス 0.605 ドル × 2.4 ＝ 1.45 ドル → −0.40 ドルで見送り。1 回の上限 1 ドル（x_per_tx_usd）も超える。
- 契約を作ってデプロイしても、代金だけ払って 1 回も送れない見込み。
- 足した測定：単位に send_net_usd・sendable（送る係の見積もりでも黒字だった回数）・best_send_net_usd。sendable が 1 以上になったら契約を作る。

## 本番で動いている単位

| 単位 | positive_verified（前 → 今） | 判定 |
|---|---|---|
| fb_liq_moonwell_split_base | 10 → 10、送信 6 件とも成功 | 継続 |
| fb_liq_moonwell_base | 1 → 1、lost 95 → 95 | 継続 |
| fb_morpho_hold_arb・fb_morpho_hold_base | 8 → 8、9 → 9（base の lost 57 → 58） | wait：担保を持ち続ける手口なので出さない |

## wait（待っている出来事）
- 新しい単位
  - fb_keeper_curve_fees_eth（60 回）：毎週月曜の手数料の回収。
  - fb_redeem_zkusd_linea（32 回）・fb_redeem_lai_bsc（79 回）：償還の値段より安い売り物。
  - fb_liq_moola_celo（70 回）：HF<1 の借り手。いまの借り手は 4 人。
  - fb_liq_morpho_base_v4 は 12-19 に消した単位の古い行が成績表に残っているだけ（判定しない）。
- fb_liq_morpho_eth（306 回）：errors 18、lost 1 → 2。売れない担保の取り消しが多い。回数を理由に止めない。
- 審査済みの fb_liq_*：HF<1 で小口でない借り手。fb_liq_sumer_base・fb_liq_euler_base_c64f・fb_liq_moonwell_op は runs≥300・プラス 0 だが、清算待ちとして残した。
- fb_liq_aavefork_bsc_cb06：借り手 1,240 → 1,312、さかのぼりは 135,140,948 まで（下限 124,828,935）、1 回 2.94 → 19.71 秒。さかのぼりの幅を戻した直し（P136）の後なので、読み終えてから遅さが戻るかを見る。
- ds_*：確かめた positive は 0。累計は信じない（P127）。残りの cx_*：runs 300 未満。
- 多くの単位の last_error は中継（127.0.0.1:8545）への接続の断り。中継の再起動の時間と見ているが、未確認。

## 1A に一番近い候補と足りないもの
fb_peg_frxusd_eth：足りないのは、受け取りが約 1.5 ドルを超える差（ガス 0.33 gwei のとき）と、先を越されない速さ。
