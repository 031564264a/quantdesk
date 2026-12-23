// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_auction_comet_multi.py が anvil に置く、Comet・貸し手・プールのまね（本番では使わない）。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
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

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

/// Comet のまね。値段は 8 桁のドル、base は 1 ドル・6 桁、資産は 18 桁、割引 5%。
contract MockComet {
    error InsufficientReserves();
    error NotForSale();

    event BuyCollateral(address indexed buyer, address indexed asset, uint256 baseAmount, uint256 collateralAmount);

    address public baseToken;
    uint256 public baseScale = 1e6;
    address[] public assets;
    mapping(address => uint256) public getPrice; // 窓口の番地は資産の番地と同じにする
    bool public closed;

    constructor(address b) {
        baseToken = b;
    }

    function add(address a, uint256 p) external {
        assets.push(a);
        getPrice[a] = p;
    }

    function setClosed(bool c) external {
        closed = c;
    }

    function numAssets() external view returns (uint8) {
        return uint8(assets.length);
    }

    function getAssetInfo(uint8 i) external view returns (uint8, address, address, uint64, uint64, uint64, uint64, uint128) {
        return (i, assets[i], assets[i], 1e18, 0, 0, 0, 0);
    }

    function getCollateralReserves(address a) public view returns (uint256) {
        return Token(a).balanceOf(address(this));
    }

    function quoteCollateral(address a, uint256 base) public view returns (uint256) {
        return base * 1e20 * 100 / (getPrice[a] * 95);
    }

    function buyCollateral(address a, uint256 minAmount, uint256 base, address to) external {
        if (closed) revert NotForSale();
        Token(baseToken).transferFrom(msg.sender, address(this), base);
        uint256 q = quoteCollateral(a, base);
        require(q >= minAmount, "slip");
        if (q > getCollateralReserves(a)) revert InsufficientReserves();
        Token(a).transfer(to, q);
        emit BuyCollateral(msg.sender, a, base, q);
    }
}

interface IFlashSimple {
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params) external returns (bool);
}

/// Aave v3 の flashLoanSimple のまね（手数料 0.05%）
contract MockLender {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 premium = amount * 5 / 10000;
        Token(asset).transfer(receiver, amount);
        require(IFlashSimple(receiver).executeOperation(asset, amount, premium, msg.sender, params), "cb");
        Token(asset).transferFrom(receiver, address(this), amount + premium);
    }

    /// 他人が始めたフラッシュローンのまね（initiator が違う）
    function poke(address receiver, address asset) external {
        IFlashSimple(receiver).executeOperation(asset, 1, 0, msg.sender, "");
    }
}

interface ICLCb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：tin 1e18 個 = rate 個の tout（tin → tout だけ）。大きく売ると cap を超えた分は値が付かない（浅い売り場）。
contract MockCLPool {
    address public tin;
    address public tout;
    uint256 public rate;
    uint256 public cap;
    uint8 public cb;

    constructor(address a, address b, uint256 r, uint256 c, uint8 k) {
        (tin, tout, rate, cap, cb) = (a, b, r, c, k);
    }

    function swap(address to, bool zeroForOne, int256 amt, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(zeroForOne == (tin < tout), "dir");
        uint256 sold = uint256(amt) > cap ? cap : uint256(amt);
        uint256 out = sold * rate / 1e18;
        Token(tout).transfer(to, out);
        if (cb == 3) amt = int256(sold); // 一部だけ引き取る（値段の限界に当たった本物のプールと同じ）
        (a0, a1) = zeroForOne ? (amt, -int256(out)) : (-int256(out), amt);
        uint256 b = Token(tin).balanceOf(address(this));
        if (cb == 1) ICLCb(msg.sender).algebraSwapCallback(a0, a1, data);
        else if (cb == 2) ICLCb(msg.sender).pancakeV3SwapCallback(a0, a1, data);
        else ICLCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(tin).balanceOf(address(this)) >= b + uint256(amt), "IIA");
    }
}

/// Curve の 2 つ組のまね：0 番＝native の ETH、1 番＝coin。1 → 0 だけ、1 対 rate（1e18 が等価）で ETH を払う。
contract MockCurveEth {
    address public coin;
    uint256 public rate;

    constructor(address c, uint256 r) payable {
        (coin, rate) = (c, r);
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256 dy) {
        require(i == 1 && j == 0, "dir");
        dy = _ex(dx, minDy);
    }

    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external returns (uint256 dy) {
        require(i == 1 && j == 0, "dir");
        dy = _ex(dx, minDy);
    }

    function _ex(uint256 dx, uint256 minDy) private returns (uint256 dy) {
        Token(coin).transferFrom(msg.sender, address(this), dx);
        dy = dx * rate / 1e18;
        require(dy >= minDy, "min");
        (bool ok,) = msg.sender.call{value: dy}("");
        require(ok, "eth");
    }
}

/// まとめ読み（本物の Multicall3 の tryAggregate・getBlockNumber と同じ形）
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function getBlockNumber() external view returns (uint256) {
        return block.number;
    }

    /// Arbitrum のまね：契約の中から見える番号が本当の番号と違う
    function tenTimesBlockNumber() external view returns (uint256) {
        return block.number * 10;
    }

    function tryAggregate(bool, Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
