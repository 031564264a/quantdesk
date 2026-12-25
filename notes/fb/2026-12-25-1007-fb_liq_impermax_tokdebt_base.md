# fb_liq_impermax_tokdebt_base（Base の Tarot。借金が現金でない側の清算を、同じ通貨の別の貸し出し口から借りて取る）

作り手：builder-fable-pc（Fable 5.2）、2026-12-25 10:07 JST。paper。live/ai_reviewed.json には載せていない。

## 仮説
今の単位 fb_liq_impermax_base は、借金が TAROT などの時に「Morpho で WETH を借りる → 同じ組で借金の全額を買う（手数料 1%）→ 清算 → ほどく → 余りを売る（1%）」で、
同じ清算の下見は +0.30 ドルだった。相手（0x7ea9cc581bd721335c7c51a47bec4f561aa57832）は同じ清算で 約 3.9 ドル残している。
差は「借金の通貨そのものを、別の池の貸し出し口から 0.01% で借りる」所にある、という仮説。

## 測定（公開 RPC、tools/rpc_quick.py。12-25 09:55〜10:07 JST）
- 相手の取引 0x38c271c8b6cabcead7ec5c287848f2b4c2a5161b67e98e41c203026f0e2f6aa0（ブロック 74840817、status 1、ガス 852,945・0.000348528 ETH）。
  受領書の増減：借りた先 0xe46b5c98a03b31faaa16562f0a5c3191610e2e6d に +4.0238 TAROT（＝借りた 40,237.895 の 0.01%）、送り主に +0.002516881 WETH。
- 呼び返しの名前：0xe46b5c98… の eth_getCode（27,600 文字）に `tarotBorrow(address,address,uint256,bytes)` の selector 0x6d29e7fc が**ある**。
  `impermaxBorrow` 0x876d9d9e は**無い**。`borrow(address,address,uint256,bytes)` 0x1e7dcc0d・`BORROW_FEE()`（＝1e14＝0.01%）・`totalBalance()` はある。
  underlying() ＝ TAROT、factory() ＝ 0xeb5809eb0f79aab6e53e6374258b29a244dfc12d（清算する側の 0xc7703c21… と同じ Tarot の工場）。
- 借りる先の探し方：今の単位の MARKETS の貸し出し口の factory() から工場 2 つ（0xeb5809eb… 11 池＝Tarot、0x66ca66e0… 60 池＝Impermax）を得て、
  allLendingPools → getLendingPool → 各貸し出し口の underlying・totalBalance・BORROW_FEE を全部読んだ。自分の池の口のほかに現金があるのは：
  - TAROT：0xe46b5c98…（273,494 枚）。
  - AERO：0x1d63c27367dd5a8c86b59934645df46d5486240f（12,049 枚）・0x08383d1f85e1c5f6f1b08f005fb48c93a41ca2c7（940 枚）、ほかの AERO の池の口 0x51f51ccf…（11,805）・0x4d12d8a3…（2,235）。4 つとも getCode に 0x6d29e7fc あり。
  - **TKN・MET・OX・ICL は借りる先が無い**（TKN は Impermax の口に 70 枚だけ。MET・OX・ICL は自分の池の口だけ）。この 4 つは no_source に名前を出して試算しない。
- 自分の契約（live/Contract.sol）を、ブロック 74840816 の状態＋時刻 +2 秒（1798158540）に state override で置き、同じ借り手 0x4a4037e5… の同じ額（40,237.895 TAROT）を流した：
  - 手元の WETH を全部使って買う形（相手と同じ）：**0.002516938 WETH**（相手 0.002516881。ETH 1,557.93 ドルで 3.92 ドル）。
  - 足りない分だけ買う形（買う WETH 0.1485。0.1483 では足りず取り消し、0.1487 は 0.002563785）：**0.002567765 WETH ＝ 約 4.00 ドル**。
  - ガスの見積もり（eth_estimateGas）1,067,210。相手のガス価格（0.409 gwei）なら 約 0.68 ドル、ふだんの価格ならほぼ 0。
  - 時刻を進めない 74840816 のままでは `Tarot: INSUFFICIENT_SHORTFALL` で取り消し（＝相手は割れた最初のブロックで取った）。
  - 0.1485 は手で 3 点試した値。単位の式（model。余裕 0.15%）がこのブロックで出す値は、中継ごしの読みが要るので未確認（足りなければ「全部使う形」に自動で落ちる）。

## 結論
| | 同じ清算（借金 40,238 TAROT ≒ 460 ドル）の残り |
|---|---|
| 前（fb_liq_impermax_base の下見、Morpho で WETH を借りて全額を買う） | +0.30 ドル |
| 後（この単位の契約、過去の状態での再現。ガスの前） | +3.92〜4.00 ドル（ガスの後 約 3.3〜4.0 ドル） |
| 相手（受領書） | +3.92 ドル（ガスの後 +3.38 ドル） |

仮説は合っていた。採算は相手と同じになった。ただし速さは別：相手は割れた最初のブロックで取り、今の単位の見込みの時刻は実際より 156 秒遅かった。
見てから送る形の勝率は未測定（低い見込み）。この単位は race_cum と rehearsal で測る。

## 作ったもの
- bots/fb_liq_impermax_tokdebt_base/unit.py：借金が現金でない側だけを見る。現金（WETH・USDC・USDbC）の側は今の単位の仕事なので依頼を出さない。
- live/Contract.sol（TarotTokenDebtLiquidator）・live/live.yaml（entry liquidate、atomic_revert）。owner だけ・呼び返しは自分が始めた borrow の相手からだけ・
  現金が minProfit 増えなければ取り消し・余った通貨は全部現金に替える・現金は全部 owner へ。
- tests/test_fb_liq_impermax_tokdebt_base.py：11 件（うち 4 件は anvil・solc 0.8.24 で本物の契約を動かす。この PC では飛ばさずに通った）。

## 判定役へ（本番に要ること）
- **live/ai_live.py の CALLBACKS に `tarotBorrow` が無い**ので、今は静的検査が「tarotBorrow を owner 以外が呼べる」を 1 件出して、置かれない。
  Tarot の Borrowable が必ず呼ぶ名前（変えられない）。契約は `msg.sender != active || sender != address(this)` で断る（テスト test_refusals）。作り手は live/ に触れないので足していない。
- 相手の受領書の残りは 1 件 3.38 ドル（0.05 ドル以上）なので live/ を付けた。デプロイ代が何日で戻るかは、勝率が未測定なので書けない。
- 残り：借りる先の無い 4 通貨（TKN の借金 5,660 枚・MET 15,386 枚）は今の単位の形のまま。Impermax の工場（0x66ca66e0…）の口は BORROW_FEE 0 だが、
  呼び返しの名前（impermaxBorrow の見込み）は未確認で、現金も 70 枚以下なので使っていない。
