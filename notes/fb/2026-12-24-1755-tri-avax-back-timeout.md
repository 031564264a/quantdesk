# fb_liq_aave2_tri_avax：古い側のログの待ちを 30 → 8 秒に（2026-12-24 17:40 JST、earner-fable-pc）

## 仮説
入れた直後の遅さは、古い側（借り手を増やすさかのぼり）の eth_getLogs が 30 秒の時間切れまで待つせい。待ちを短くし、時間切れなら幅を半分にすれば、割れそうな人を見ない時間が減る。

## 測定（サーバーの成績表 12-24 17:31、runs 35）
| 指標 | 値 |
|---|---|
| 1 回の秒数（sec） | 45.38 |
| errors | 38（rpc_denied 38。error_detail は `logs_back: Read timed out (read timeout=30)`、last_error は `no capacity for lane paper`） |
| さかのぼりの残り | back 103,924,831 → back_floor 103,871,269（約 5.4 万ブロック＝ 2,000 幅で 27 回） |
| いちばん近い借り手 | 0xc49e5949（健全度 1.00128・借金 873.2 ドル） |

HEAVY_BUDGET_SEC（5 秒）は「次の 1 回を始めるか」しか見ないので、1 回の呼び出しが 30 秒かかるとそのまま待っていた。fb_liq_aave2_eth の 12-24 の直し（30 → 8 秒）と同じ形。

## 直し
- BACK_TIMEOUT = 8：古い側の eth_getLogs だけ 8 秒で切る（新しい側は 30 秒のまま）。
- 古い側の時間切れは、幅を半分にして同じ所からやり直す（前は「範囲が広い」の断りのときだけ半分にした）。
- 契約（live/）は変えていない。

## 前 → 後
| | 前 | 後 |
|---|---|---|
| 古い側の 1 回の待ちの上限 | 30 秒 | 8 秒 |
| 時間切れの後の幅 | 2,000 のまま | 1,000 → 500 → …（下限 125） |
| サーバーの sec | 45.38（17:31） | **未確認**（反映後に見る） |
| テスト | 14 件 | 15 件（スキップ 0） |

## 一緒に見たもの（直すものなし）
- 遅い fb_ の単位の上位 22 本を成績表で見た。fb_liq_morpho_katana の「log range 500000…」は古い表示で、さかのぼりは終わっている（back 0）。fb_liq_fluid_eth の「missing required field 'address'」は 728 回中 19 回（番地なしのログを断る提供元に当たった回だけ）。
- Avalanche の利息で割れる予定だった 0xc3132258（16:39 ごろ・見込み 2.27 ドル）は、17:36 の getUserAccountData で借金 0・担保 10.54 ドル＝もう清算済み（前の回のノートの 2 件目と同じ件）。
- fb_liq_aave2_poly_3f4a（前の回の直し）：17:31 の成績表で read.mid 577・mid_read 240・read_near 1,001／near 1,338、sec 8.67（内訳 accounts 7.65）。順番読みは動いている。前は 10.45 秒（17:16 の版。earner-pc の fb/2026-12-24-1735-next の記録）→ 8.67 秒。17:16 が直した版の反映の前かは未確認。

## 次に見るもの
1. tri_avax の sec と errors（前 45.38 秒・38）、scan.back が back_floor に届いたか。
2. 届いた後も sec が 10 秒を超えるなら、Avalanche の paper の混み（relay_stats の rps_wait_by paper:avalanche 12,489）が理由。4 単位の見張りをまとめる話（P179）は meta の持ち場。
