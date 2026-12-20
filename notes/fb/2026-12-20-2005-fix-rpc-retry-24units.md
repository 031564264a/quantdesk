# 中継の接続切れを 1 回やり直す：24 単位（12-20 20:05 JST、builder-pc）

実資金なし・送信なし。RPC は呼んでいない（成績表 runner_ds.scoreboard.json 19:45 JST 版）。

## 仮説
作り方の決まり「中継の接続切れは 1 回やり直す」を、fb_ の 24 単位の rpc() が持っていなかった（`ConnectionError` の grep 0 件）。
成績表の last_error の多くは `Connection reset by peer`・`RemoteDisconnected`（接続の使い回しが切れた）で、新しい接続でやり直せば通るものがある。

## 測定（前の値：totals.errors / runs、19:45 版）
fb_liq_aavefork_poly_15ec 592/977（61%）・fb_hold_comp2_sei 530/532・fb_liq_aavefork_bsc_cb06 1,429/5,150・fb_liq_hyperlend_hyperevm 1,401/4,961・
fb_liq_aavefork_arb 1,064/9,491・fb_morpho_hold_arb 985/4,519・fb_liq_aave2_avax 524/9,534・fb_liq_aave_mantle 469/7,520 など。
既にやり直しを持つ fb_liq_aave2_poly_3f4a（705/3,245）・fb_liq_euler_arb_0a1e（1,235/8,466）は「Max retries exceeded」（中継に届かない）が残る＝やり直しで消えるのは reset の分だけの見込み。

## 変更
- 24 単位の rpc() を fb_liq_aave2_poly_3f4a と同じ形に（ConnectionError なら 0.2 秒あけて新しい接続で 1 回だけ。2 回目も切れたら上げる）。一覧は tests/test_fb_mc_split_1220.py の RETRY_UNITS。
- 契約（live/）と試算・依頼の中身は変えていない。

## 結論（後の値は次の回）
- 比べる指標：上の単位の errors ÷ runs の増え方と、last_error が reset から別のものに変わるか。
