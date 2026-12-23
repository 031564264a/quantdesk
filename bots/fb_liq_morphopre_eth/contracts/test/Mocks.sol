// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// テスト専用のまね（本番では使わない）。早期清算の計算は Morpho の PreLiquidation と同じ式・同じ丸めで、上限を 1 でも超えたら断る。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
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

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

struct PreParams {
    uint256 preLltv;
    uint256 preLCF1;
    uint256 preLCF2;
    uint256 preLIF1;
    uint256 preLIF2;
    address oracle;
}

contract MockOracle {
    uint256 public price;

    function set(uint256 p) external {
        price = p;
    }
}

contract MockIrm {
    function borrowRateView(MarketParams memory, uint128[6] memory) external pure returns (uint256) {
        return 0;
    }
}

interface ICb {
    function onPreLiquidate(uint256, bytes calldata) external;
    function onMorphoRepay(uint256, bytes calldata) external;
}

contract MockMorpho {
    struct P {
        uint256 supplyShares;
        uint128 borrowShares;
        uint128 collateral;
    }

    mapping(bytes32 => mapping(address => P)) public position;
    mapping(address => mapping(address => bool)) public isAuthorized;
    uint128 public assets;
    uint128 public shares;

    function setMarket(uint128 a, uint128 s) external {
        (assets, shares) = (a, s);
    }

    function set(bytes32 id, address user, uint128 borrowShares, uint128 collateral, address pre, bool ok) external {
        position[id][user] = P(0, borrowShares, collateral);
        isAuthorized[user][pre] = ok;
    }

    function market(bytes32) external view returns (uint128, uint128, uint128, uint128, uint128, uint128) {
        return (assets, shares, assets, shares, uint128(block.timestamp), 0);
    }

    function accrueInterest(MarketParams memory) external {}

    function repay(MarketParams memory mp, uint256, uint256 sh, address user, bytes calldata data) external returns (uint256 a) {
        a = (sh * (uint256(assets) + 1) + uint256(shares) + 1e6 - 1) / (uint256(shares) + 1e6);
        position[keccak256(abi.encode(mp))][user].borrowShares -= uint128(sh);
        ICb(msg.sender).onMorphoRepay(a, data);
        Token(mp.loanToken).transferFrom(msg.sender, address(this), a);
    }

    function withdrawCollateral(MarketParams memory mp, uint256 a, address user, address to) external {
        require(isAuthorized[user][msg.sender], "unauthorized");
        position[keccak256(abi.encode(mp))][user].collateral -= uint128(a);
        Token(mp.collateralToken).transfer(to, a);
    }
}

contract MockPre {
    MarketParams private mp;
    PreParams private pp;
    MockMorpho private morpho;

    constructor(address morpho_, MarketParams memory mp_, PreParams memory pp_) {
        (morpho, mp, pp) = (MockMorpho(morpho_), mp_, pp_);
    }

    function marketParams() external view returns (MarketParams memory) {
        return mp;
    }

    function preLiquidationParams() external view returns (PreParams memory) {
        return pp;
    }

    function preLiquidate(address user, uint256 seized, uint256 sh, bytes calldata data) external returns (uint256, uint256) {
        require((seized == 0) != (sh == 0), "inconsistent");
        seized = _seize(user, sh);
        uint256 paid = morpho.repay(mp, 0, sh, user, abi.encode(seized, user, msg.sender, data));
        return (seized, paid);
    }

    function _seize(address user, uint256 sh) private view returns (uint256) {
        uint256 price = MockOracle(pp.oracle).price();
        uint256 ts = uint256(morpho.shares()) + 1e6;
        uint256 ta = uint256(morpho.assets()) + 1;
        uint256 q;
        {
            (, uint128 bs, uint128 col) = morpho.position(keccak256(abi.encode(mp)), user);
            uint256 quoted = uint256(col) * price / 1e36;
            uint256 debt = (uint256(bs) * ta + ts - 1) / ts;
            require(debt <= quoted * mp.lltv / 1e18, "liquidatable");
            require(debt > quoted * pp.preLltv / 1e18, "healthy");
            q = ((debt * 1e18 + quoted - 1) / quoted - pp.preLltv) * 1e18 / (mp.lltv - pp.preLltv);
            require(sh <= uint256(bs) * (q * (pp.preLCF2 - pp.preLCF1) / 1e18 + pp.preLCF1) / 1e18, "too large");
        }
        uint256 lif = q * (pp.preLIF2 - pp.preLIF1) / 1e18 + pp.preLIF1;
        return (sh * ta / ts) * lif / 1e18 * 1e36 / price;
    }

    function onMorphoRepay(uint256 repaid, bytes calldata cb) external {
        require(msg.sender == address(morpho), "not morpho");
        (uint256 seized, address user, address who, bytes memory data) = abi.decode(cb, (uint256, address, address, bytes));
        morpho.withdrawCollateral(mp, seized, user, who);
        if (data.length > 0) ICb(who).onPreLiquidate(repaid, data);
        Token(mp.loanToken).transferFrom(who, address(this), repaid);
        Token(mp.loanToken).approve(address(morpho), repaid);
    }
}

contract MockFactory {
    mapping(address => bool) public isPreLiquidation;
    mapping(bytes32 => address) private pools;

    function add(address p) external {
        isPreLiquidation[p] = true;
    }

    function setPool(address a, address b, uint24 fee, address p) external {
        pools[keccak256(abi.encode(a, b, fee))] = p;
        pools[keccak256(abi.encode(b, a, fee))] = p;
    }

    function getPool(address a, address b, uint24 fee) external view returns (address) {
        return pools[keccak256(abi.encode(a, b, fee))];
    }
}

interface ISwapCb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

/// 決まった値段（担保 1e8 あたり rate）で担保を買い取る。takePct < 100 なら途中で止まる（売り残し）。
contract MockCLPool {
    Token private coll;
    Token private loan;
    uint256 private rate;
    uint256 private takePct;

    constructor(address c, address l, uint256 r, uint256 t) {
        (coll, loan, rate, takePct) = (Token(c), Token(l), r, t);
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160, bytes calldata d) external returns (int256, int256) {
        uint256 x = uint256(amount) * takePct / 100;
        uint256 out = x * rate / 1e8;
        loan.transfer(to, out);
        uint256 b = coll.balanceOf(address(this));
        if (zeroForOne) ISwapCb(msg.sender).uniswapV3SwapCallback(int256(x), -int256(out), d);
        else ISwapCb(msg.sender).uniswapV3SwapCallback(-int256(out), int256(x), d);
        require(coll.balanceOf(address(this)) >= b + x, "unpaid");
        return (0, 0);
    }

    function poke(address who) external {
        ISwapCb(who).uniswapV3SwapCallback(1, 0, "");
    }
}

contract MockMulticall {
    struct Call {
        address target;
        bytes data;
    }

    struct Result {
        bool ok;
        bytes ret;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].ok, r[i].ret) = c[i].target.call(c[i].data);
    }

    function getCurrentBlockTimestamp() external view returns (uint256) {
        return block.timestamp;
    }
}
