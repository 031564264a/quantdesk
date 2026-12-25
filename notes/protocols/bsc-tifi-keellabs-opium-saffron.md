# bsc の小さい 4 つ（TiFi・KeelLabs・Opium・Saffron Vaults）：候補はどれも自分の預け入れの引き出し（2026-12-25、scout-pc）
出典：wiki status/llama_survey/bsc.json の senders（サーバーが受領書から出した値）。受領書を自分では読み直していない。
| 名前 | TVL（bsc） | 候補の送り主 | 呼んだ所・関数 | 見立て | 判定 |
|---|---|---|---|---|---|
| TiFi | 約 5,240 ドル | 0x4b70763e・0xda72319e・0x780a23f6・0x29e94652 | 0x407993575c91ce7643a4d4ccacc9a98c36ee1bbe の 0x6198e339（unlock(uint256)） | 置いてあったコインを外す本人とみられる。受け取りは 1 種類だけで、24,000・144,000・23,000 枚とちょうどの数 | 取れない（自分の預け入れ） |
| KeelLabs | 約 7 ドル | 0x02a0937cb0153633856489b46a72424fede7a16e | 0xc5826a3a80a65945264a9d3f789444f326bc516f の 0xc35da048（代理の契約） | 4 回で USDC 0.5067、ガス 0.0000721 BNB | 取れない（塵。だれでも呼べるかは未確認） |
| KeelLabs | 同上 | 0xe3a122325d41cdd1b0ae61d2d632c6b44143cc1f | 0x46a15b0b（流動性の証書の管理）の collect | 自分の証書の手数料の受け取り | 取れない（自分の元手） |
| Opium | 約 4 ドル | 0x036ec4bd4acd31a9e28030763615ac05968f4e77 | 0x7b8a01b3（同じく証書の管理）の multicall | 同上 | 取れない |
| Saffron Vaults | 約 0.15 ドル | 0x863226d9b03ee1dbb53238509f6423d6a74c5ebd・0xd3a400c17a7e3ceebf7618bf6c1cb7dea57c3bb3 | 0x7b8a01b3 の collect・multicall | 同上 | 取れない |
- 調査の表の contracts_live に、共用の証書の管理の契約（0x46a15b0b・0x7b8a01b3）が入っている。その契約を使う無関係な人が候補に出る＝Opium・Saffron・KeelLabs の行はプロトコルの稼ぎ手ではない。
