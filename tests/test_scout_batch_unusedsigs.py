import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("usg", os.path.join(HERE, "..", "tools", "scout_batch_unusedsigs.py"))
usg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usg)


def test_topic_transfer():
    assert usg.topic("Transfer(address,address,uint256)") == "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def test_unused_filters_by_prefix():
    t = usg.topic("Transfer(address,address,uint256)")
    text = "…" + t[:18] + "…"
    res = usg.unused(["Transfer(address,address,uint256)", "# comment", "", "Approval(address,address,uint256)"], text)
    assert [s for s, _ in res] == ["Approval(address,address,uint256)"]
