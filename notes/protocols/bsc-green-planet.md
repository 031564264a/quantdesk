# bsc Green Planet（Compound v2 型の貸し借り、2026-12-24 16:49 JST、scout-pc）

見た理由：清算が台帳に 1 度も出ず、番地も名前もノートに無かった（調査の表では no_logs、DefiLlama の TVL 約 150 万ドル＝読んだ数字）。
読んだ番地：Comptroller 0xf54f9e7070a1584532572a6f640f09c606bb9a83（30 市場、closeFactor 0）と 0x1e0c9d09f9995b95ec4175aaa18b49f49f6165a3（15 市場、closeFactor 0.5・報酬 1.08）。bsc の公開 RPC、最新ブロックは 約 141,179,284。

測定（値段は契約の係の値）：
- 1 つ目：借金は利息で膨れて BNB だけで 2,254 億ドルと出る。係数 closeFactor が 0 なので清算できない。BNB・ETH・BTCB・USDC・USDT の現金はどれも 0。
- 2 つ目：BNB・ETH・BTCB・USDC・USDT・DAI の現金は 0（借金は残っている）。担保として値段の付く現金は gBNBx 0xe39fa6154cce2f859bc6976cd19a0d49f4962428 の 14.0 BNBx（約 1.02 万ドル）、gBUSD 1,425 ドル、自前のトークン（GAMMA・AQUA）だけ。
- gBNBx の accrueInterest() は無関係の番地からの eth_call で取り消し。Compound v2 の標準の作りなら、清算も引き出しも先にこれを呼ぶので、14 BNBx は動かせない見込み（取り消しの理由と、清算そのものの試算は未確認）。

判定：**取れない**。残っている現金は引き出しの道が止まっているか、値の付かないトークン。
