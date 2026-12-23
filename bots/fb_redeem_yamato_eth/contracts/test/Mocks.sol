// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番では使わない）。契約の宛先は定数なので、anvil_setCode で本物の番地に置いて使う（constructor は使わない）。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function burn(address from, uint256 a) external {
        balanceOf[from] -= a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address from, address to, uint256 a) external returns (bool) {
        allowance[from][msg.sender] -= a;
        balanceOf[from] -= a;
        balanceOf[to] += a;
        return true;
    }

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}

interface ICallback {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
}

contract MockMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Token(token).transfer(msg.sender, assets);
        ICallback(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }

    /// なりすまし：借りていないのにコールバックだけを呼ぶ
    function poke(address to, bytes calldata data) external {
        ICallback(to).onMorphoFlashLoan(1, data);
    }
}

/// coin0 ⇔ coin1。値段 px（coin0 1 枚の coin1）。大きく買うほど悪くなる（dx ÷ (dx ＋ 深さ)）。手数料 0.5%。
contract MockCurve {
    address[2] public coins;
    uint256 public px;
    uint256 public depth0;

    function set(address a, address b, uint256 px_, uint256 depth0_) external {
        (coins[0], coins[1], px, depth0) = (a, b, px_, depth0_);
    }

    function get_dy(uint256 i, uint256 j, uint256 dx) public view returns (uint256) {
        require(i != j && dx > 0);
        uint256 d = i == 0 ? depth0 : depth0 * px / 1e18;
        uint256 flat = i == 0 ? dx * px / 1e18 : dx * 1e18 / px;
        return flat * d / (d + dx) * 995 / 1000;
    }

    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external returns (uint256 dy) {
        dy = get_dy(i, j, dx);
        require(dy >= minDy, "Slippage");
        Token(coins[i]).transferFrom(msg.sender, address(this), dx);
        Token(coins[j]).transfer(msg.sender, dy);
    }
}

/// Yamato・優先順位の表・値段・Chainlink を 1 つにまとめたまね。償還できる量は room まで、1% の上乗せつき。
contract MockYamato {
    Token cjpy;
    uint256 public getPrice;
    uint256 public room;
    uint256 public getRedeemablesCap;

    function set(address c, uint256 price, uint256 room_, uint256 cap) external {
        (cjpy, getPrice, room, getRedeemablesCap) = (Token(c), price, room_, cap);
    }

    function latestAnswer() external pure returns (int256) {
        return 1400e8;
    }

    event Redeemed(uint256 amount);

    function redeem(uint256 amount, bool isCore) external {
        require(!isCore, "core");
        require(cjpy.balanceOf(msg.sender) >= amount, "Insufficient currency balance to redeem");
        uint256 r = amount < room ? amount : room;
        require(r > 0, "No pledges are redeemed.");
        room -= r;
        if (room == 0) getRedeemablesCap = 0;
        cjpy.burn(msg.sender, r);
        (bool ok,) = msg.sender.call{value: r * 101 / 100 * 1e18 / getPrice}("");
        require(ok, "eth");
    }

    receive() external payable {}
}

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Result {
        bool ok;
        bytes ret;
    }

    function getBlockNumber() external view returns (uint256) {
        return block.number;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].ok, r[i].ret) = c[i].target.call(c[i].data);
    }
}
