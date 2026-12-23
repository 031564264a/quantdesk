"""tools/scout_batch_llama_unseen.py：番地も名前もノートに無い行だけが残ること。"""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "scout_batch_llama_unseen", os.path.join(HERE, "..", "tools", "scout_batch_llama_unseen.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_unseen_rows_filters_by_address_and_name():
    files = {"x": {"relay_chain": "base", "protocols": [
        {"name": "Seen By Addr", "slug": "seen-by-addr", "category": "Lending", "tvl_chain": 9e6,
         "contracts_live": ["0xAAAAaaaa11111111111111111111111111111111"]},
        {"name": "KnownName", "slug": "knownname", "category": "Lending", "tvl_chain": 8e6,
         "contracts_live": ["0xbbbbbbbb11111111111111111111111111111111"]},
        {"name": "Parent", "tvl_chain": 7e6, "parts": [
            {"name": "Fresh One", "slug": "fresh-one", "category": "CDP",
             "contracts_live": ["0xcccccccc11111111111111111111111111111111"], "reason": "no_logs"}]},
        {"name": "Small", "slug": "small-thing", "category": "Lending", "tvl_chain": 10,
         "contracts_live": ["0xdddddddd11111111111111111111111111111111"]},
        {"name": "A Dex", "slug": "a-dex-thing", "category": "Dexs", "tvl_chain": 9e6,
         "contracts_live": ["0xeeeeeeee11111111111111111111111111111111"]},
    ]}}
    text = "… 0xaaaaaaaa … knownname …"
    rows = mod.unseen_rows(files, text, cats={"Lending", "CDP"}, min_tvl=1000)
    assert [r["slug"] for r in rows] == ["fresh-one"]
    assert rows[0]["chain"] == "base" and rows[0]["tvl"] == 7e6
