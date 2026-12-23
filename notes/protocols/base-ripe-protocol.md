# base Ripe Protocol（GREEN の貸し借り。調査の表 row 7342、TVL 約 3.6 万ドル、理由 no_logs）

2026-12-23 22:05 JST、scout-fable-pc。公開 RPC（tools/rpc_quick.py）で読んだ。判定：**取れない（小さい・清算も競売も出ていない）**。

- 表の番地 8 つは本体ではなかった：0x2a0a59d6b975828e781ecac125dba40d7ee5ddc0 は RIPE（トークン）、0x765824ad2ed0ecb70ecc25b0cf285832b335d6a9 は RIPE／WETH のプール、0xd6c283655b42fa0eb2685f7ab819784f071459dc は GREEN／USDC のプール、残りは預かり証のトークン。約 26 時間のログ 53 取引は、公開の入口（0x346ec0fa…・0xc87de04e…）を通した RIPE の売り買い（例 0xccda797a0c8f579a6e6b5c0b5eab0fb797382415bf3a137ca0bf0c187613d0ec：USDC 50.99 → RIPE 373.5）。
- 本体の探し方：GREEN（0xd1eac76497d06cf15475a5e3984d5bc03de7c707）の ripeHq() が登録簿 0x6162df1b329e157479f8f1407e888260e0ec3d2b を返す。getAddr(1〜24) で 24 個の番地（1 GREEN、2 0xaa0f1348…、3 RIPE、4〜24 が部門の契約）。
- 測定：GREEN の発行は 59,375 枚。部門の契約 22 個のログを直近 約 31 万ブロック（約 17 時間）読むと 110 取引で、中身は報酬の受け取り（0xae87deb25bc5030991aa5e27cbab38f37a112c13 の印 0x6b0d92ac が 89 件、例 0x524050e0ebb572ecad7c8ce31f180bcdea8c7272734f579fad4fb063df53c6af：RIPE 163 枚の発行）と預かり証の出入りだけ。清算・競売・keeper への支払いらしい印は 0 件。
- 誰が・どの関数で：利用者が自分の報酬を受け取る（0xae87deb2… の 0x815a4392）。keeper の仕事としての取り手は見つからない。
- 確かめていないこと：割れている借り手がいまいるか（部門の関数名が分からず、状態を読んでいない）。値下がりの日（12-05）のログ。次に見るなら 12-05 07:00〜09:00 JST の 22 個のログを依頼に出す。
