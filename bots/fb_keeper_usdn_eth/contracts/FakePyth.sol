// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// 試算（eth_call の state override）だけで使う、Pyth の契約の身代わり。署名を確かめず、slot 0 に置いた値段を「2 秒前の値段」として返す。
// デプロイしない。本番では使えない（本物の Pyth は署名つきの更新データが要る）。
contract FakePyth {
    int64 public price; // slot 0：1e8 倍のドル

    struct Price {
        int64 price;
        uint64 conf;
        int32 expo;
        uint256 publishTime;
    }

    struct PriceFeed {
        bytes32 id;
        Price price;
        Price emaPrice;
    }

    function _p() internal view returns (Price memory) {
        return Price(price, uint64(price / 5000), -8, block.timestamp - 2); // 幅は 0.02%
    }

    function getUpdateFee(bytes[] calldata) external pure returns (uint256) {
        return 0;
    }

    function updatePriceFeeds(bytes[] calldata) external payable {}

    function getPriceUnsafe(bytes32) external view returns (Price memory) {
        return _p();
    }

    function getPriceNoOlderThan(bytes32, uint256) external view returns (Price memory) {
        return _p();
    }

    function _feeds(bytes32[] calldata ids) internal view returns (PriceFeed[] memory f) {
        f = new PriceFeed[](ids.length);
        for (uint256 i; i < ids.length; ++i) f[i] = PriceFeed(ids[i], _p(), _p());
    }

    function parsePriceFeedUpdates(bytes[] calldata, bytes32[] calldata ids, uint64, uint64) external payable returns (PriceFeed[] memory) {
        return _feeds(ids);
    }

    function parsePriceFeedUpdatesUnique(bytes[] calldata, bytes32[] calldata ids, uint64, uint64) external payable returns (PriceFeed[] memory) {
        return _feeds(ids);
    }
}
