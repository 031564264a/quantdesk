import yaml
from quantdesk.agentdesk.wiki import DuplicatePage, Wiki
c = yaml.safe_load(open("config/agentdesk.yaml", encoding="utf-8"))["wiki"]
w = Wiki(c["path"], c["search_k"], c["dup_threshold"], c["page_types"])
A = "earner/claude-opus"
pages = [
 ("Aave v3 Ethereum の XAUT 市場のパラメータ（2026-12-13 実測）", "protocol", ["aave", "xaut", "gold", "ethereum"],
  "オンチェーンで読んだ値: XAUT は上場済み、PAXG は Core 市場に無い。\n- LTV 0%（新たに XAUT を担保に借りることはできない。既存のポジションは残る）\n"
  "- 清算ライン 75%、清算ボーナス 6%\n- aToken 0x8a2b6f94ff3a89a03e8c02ee92b55af90c9454a2、オラクル 0x54586be62e3c3580375ae3723c145253060ca0c2\n"
  "LTV 0 のため借り手は減る一方の可能性がある。清算の対象は既存ポジションのみ。"),
 ("Ethereum の無料RPCで過去ログ（eth_getLogs）を読めるのは publicnode だけだった", "infra", ["rpc", "ethereum", "getlogs"],
  "2026-12-13 に EC2 から試験: publicnode（ethereum-rpc.publicnode.com）は1万ブロックの範囲で成功。\n"
  "dRPC 無料: 100ブロック超は不可。LlamaRPC: Cloudflare の確認画面で 403。Ankr: APIキー必須。1RPC: 502。Alchemy 無料: 1回10ブロックまで。\n"
  "過去ログは publicnode を research レーンだけで使い、読み取りは Alchemy と分担する。"),
 ("RPC中継は1秒あたりの上限で断らず、少し待って送る", "pitfall", ["rpc", "relay"],
  "上限（rps）を超えた要求をすぐ『no capacity』で返していたため、過去ログを連続で読む bot が失敗し続けた。\n"
  "上限だけが理由のときは最大10秒待って送る形に修正（rpc_relay.py の _only_rps_blocked）。"),
 ("方針: 清算は全通貨を対象にし、競争の少ない担保をデータで選ぶ", "method", ["policy", "liquidation"],
  "2026-12-13 オーナー決定: 利益が取れるならゴールドに限らず全通貨に適用する。\n"
  "liq_monitor_eth が Aave v3 Ethereum の全清算を記録し、担保通貨ごとに件数・清算者の人数・最大シェア・ガス控除後の推定純益を集計する。\n"
  "候補の条件: 清算者が少ない（最大シェアが低い）、中央値の純益がプラス。ゴールドの曜日・時刻分布も同じデータから見る。"),
]
for t, ty, tags, body in pages:
    try:
        print("new", w.write(t, body, ty, A, tags))
    except DuplicatePage as e:
        print("dup->update", w.write(t, body, ty, A, tags, update=e.page_id))
