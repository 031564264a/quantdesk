# fb_liq_aave3_zksync を審査済みに載せた記録（12-23 18:00 paper-judge）

2026-12-23 18:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:f9a0df73d966c634ac0bb6f6ea2e531a1c86badc6dfd0489cb2aafdac1f6939a）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（18 回、機会 0）。契約の本体を審査済みの fb_liq_aave3_linea と比べ、違いは pancakeV3SwapCallback の追加だけと確かめた。この関数は uniswapV3SwapCallback と同じ守り（いま呼んでいるプールから、実行中だけ、決めた通貨だけ払う）。liquidate・rescue は owner だけ。貸し手のコールバックは呼び元と実行中の印を確かめる。清算の失敗・返済に足りない・minProfit 未満は全体を取り消し。利益は借入の通貨で同じ取引の中で owner へ。delegatecall なし。minProfit はガス代を含む。弱いところ：割れてから 1〜3 ブロックで取られる速さの勝負で、ふだんの機会は 0。送る直前の閉じ込めの確認が zkSync の中継で動くかは未確認（RPC の依頼 opus-20261223-1830-sendcheck-zksync の答え待ち。動かなければ送られない）。売り場の番地は依頼の中身で決まる（残高を置かないので、失うのはガス代）。12-05 の再現（9 件 +1,669.25 ドル、ガスの前、先を越されなければの額）とデプロイの見積もり 約 0.80 ドルは作った役の測定で、動かし直していない

- チェーン：zkSync Era。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：残高が足りるか（デプロイは約 0.80 ドルの見積もり）と、閉じ込めの確認が動くかを見る。送信があれば受領書の損益（received_usd − gas_usd）を見て、合計がマイナスになったら止める。
