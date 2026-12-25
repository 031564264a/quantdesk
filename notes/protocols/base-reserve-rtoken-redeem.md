# base Reserve Protocol（RToken の発行・払い戻し：bsdETH・hyUSD）
2026-12-25 10:27 JST、earner-fable-pc。ethereum の ETH+・eUSD（notes/protocols/ethereum-reserve-rtoken-redeem.md、取り手あり・残りがガスの桁）を、ガスの安い Base に当てられるかを見た（公開 RPC、tools/rpc_quick.py base）。
- 番地：bsdETH 0xCb327b99fF831bF8223cCEd12B1338FF3aA322Ff（供給 約 100.8 枚＝約 16 万ドル）、hyUSD 0xCc7FF230365bD730eE4B352cC2492CEdAC49383e（供給 約 48,226 枚）。symbol() と totalSupply() で確かめた。
- 印 Issuance・Redemption を 74,257,787〜74,857,786（60 万ブロック＝約 14 日）読んだ：**bsdETH の払い戻し 3 件だけ**（74678109 に 3.1243 枚 0x816a087a…・74678112 に 0.0998 枚 0xe3e828a8…・74679000 に 0.0264 枚 0xd1c8ed96…。3 件とも 12-21 ごろの 3 分の間）。発行 0 件、hyUSD は発行も払い戻しも 0 件。
- 判定：**作らない**。ふるいの (c)「直近 14 日に 3 回以上・最後が 3 日以内」に届かない（裁定と言えるのは多くて 1〜2 件、最後は約 4 日前）。供給が小さく、動きがほぼ無い。3 件の中身（裁定か利用者か）は読んでいない。
