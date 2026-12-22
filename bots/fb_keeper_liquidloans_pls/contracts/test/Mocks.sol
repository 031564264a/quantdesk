// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract Token {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}

/// 値段は、前から入っている新しい値が「時刻 openAt を過ぎた瞬間」に使われる（本物の待ち時間のまね）。
contract MockFeed {
    uint256 public oldPrice = 1 ether;
    uint256 public newPrice = 1 ether;
    uint256 public openAt;

    function set(uint256 o, uint256 n, uint256 at) external {
        (oldPrice, newPrice, openAt) = (o, n, at);
    }

    function fetchPrice() external view returns (uint256) {
        return block.timestamp >= openAt ? newPrice : oldPrice;
    }
}

/// VaultManager のまね。TCR が 150% より低い間は「担保の割合 < TCR」、そうでなければ「< 110%」の Vault だけを、渡された順に閉じる。
/// 1 個ごとに 200 USDL ＋ 担保の 0.5% の PLS を、まとめて呼んだ人に払う。
contract VaultManager {
    MockFeed public feed;
    Token public usdl;
    address[] public owners;
    mapping(address => uint256) public debt;
    mapping(address => uint256) public coll;

    event VaultLiquidated(address indexed _borrower, uint256 _debt, uint256 _coll, uint8 operation);

    constructor(MockFeed f, Token u) payable {
        (feed, usdl) = (f, u);
    }

    function put(address v, uint256 d, uint256 c) external {
        owners.push(v);
        (debt[v], coll[v]) = (d, c);
    }

    function getVaultOwnersCount() external view returns (uint256) {
        return owners.length;
    }

    function getVaultFromVaultOwnersArray(uint256 i) external view returns (address) {
        return owners[i];
    }

    function getCurrentICR(address v, uint256 p) public view returns (uint256) {
        return debt[v] == 0 ? type(uint256).max : coll[v] * p / debt[v];
    }

    function getEntireDebtAndColl(address v) external view returns (uint256, uint256, uint256, uint256) {
        return (debt[v], coll[v], 0, 0);
    }

    function getTCR(uint256 p) public view returns (uint256) {
        uint256 d;
        uint256 c;
        for (uint256 i; i < owners.length; ++i) (d, c) = (d + debt[owners[i]], c + coll[owners[i]]);
        return d == 0 ? type(uint256).max : c * p / d;
    }

    function batchLiquidateVaults(address[] calldata who) external {
        require(who.length != 0, "VaultManager: Calldata address array must not be empty");
        uint256 p = feed.fetchPrice();
        uint256 n;
        uint256 pay;
        for (uint256 i; i < who.length; ++i) {
            address v = who[i];
            if (debt[v] == 0) continue;
            uint256 tcr = getTCR(p);
            uint256 icr = getCurrentICR(v, p);
            if (icr >= 1.1 ether && (tcr >= 1.5 ether || icr >= tcr)) continue;
            emit VaultLiquidated(v, debt[v], coll[v], 0);
            pay += coll[v] / 200;
            (debt[v], coll[v]) = (0, 0);
            for (uint256 j; j < owners.length; ++j) {
                if (owners[j] == v) {
                    owners[j] = owners[owners.length - 1];
                    owners.pop();
                    break;
                }
            }
            ++n;
        }
        require(n != 0, "VaultManager: nothing to liquidate");
        usdl.transfer(msg.sender, n * 200 ether);
        (bool ok,) = msg.sender.call{value: pay}("");
        require(ok, "ActivePool: sending PLS failed");
    }
}

/// PulseX v2 のプールのまね（手数料 0.29%、積の確かめつき）。
contract MockPair {
    Token public token0;
    Token public token1;
    uint112 r0;
    uint112 r1;

    constructor(Token a, Token b) {
        (token0, token1) = (a, b);
    }

    function sync() external {
        (r0, r1) = (uint112(token0.balanceOf(address(this))), uint112(token1.balanceOf(address(this))));
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 0);
    }

    function swap(uint256 out0, uint256 out1, address to, bytes calldata) external {
        require(out0 == 0 && out1 != 0 && out1 < r1, "out");
        token1.transfer(to, out1);
        uint256 b0 = token0.balanceOf(address(this));
        uint256 b1 = token1.balanceOf(address(this));
        require((b0 * 10000 - (b0 - r0) * 29) * b1 >= uint256(r0) * r1 * 10000, "PulseX: K");
        (r0, r1) = (uint112(b0), uint112(b1));
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Res {
        bool ok;
        bytes data;
    }

    function getCurrentBlockTimestamp() external view returns (uint256) {
        return block.timestamp;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Res[] memory r) {
        r = new Res[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].ok, r[i].data) = c[i].target.call(c[i].data);
    }
}
