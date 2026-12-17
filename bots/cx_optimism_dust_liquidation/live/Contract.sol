// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface Token {
    function balanceOf(address) external view returns (uint256);
    function approve(address,uint256) external returns (bool);
    function transfer(address,uint256) external returns (bool);
}
interface Lending {
    function flashLoanSimple(address,address,uint256,bytes calldata,uint16) external;
    function liquidationCall(address,address,address,uint256,bool) external;
}
interface Venue {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address,bool,int256,uint160,bytes calldata) external returns (int256,int256);
}
contract OptimismDust {
    address public owner;
    address public pool;
    uint256 internal phase;
    bytes32 internal requestHash;
    address internal swapPool;
    address internal swapToken;
    uint256 internal remaining;
    struct Job {
        address user;
        address collateral;
        address debt;
        address venue;
        uint256 amount;
        uint256 minimum;
        uint256 expiry;
    }
    constructor(address owner_,address pool_) {
        require(owner_ != address(0) && pool_ != address(0));
        owner = owner_;
        pool = pool_;
    }
    function execute(address user,address collateral,address debt,address venue,uint256 amount,uint256 minProfit,uint256 expiry) external returns (uint256 profit) {
        require(msg.sender == owner);
        require(phase == 0 && amount > 0 && minProfit > 0 && block.number <= expiry);
        require(user != address(0) && debt.code.length > 0 && collateral.code.length > 0);
        require((collateral == debt && venue == address(0)) || (collateral != debt && venue.code.length > 0));
        Job memory j = Job(user,collateral,debt,venue,amount,minProfit,expiry);
        bytes memory payload = abi.encode(j);
        uint256 initial = Token(debt).balanceOf(address(this));
        requestHash = keccak256(payload);
        phase = 1;
        Lending(pool).flashLoanSimple(address(this),debt,amount,payload,0);
        require(phase == 4);
        _approve(debt,pool,0);
        profit = Token(debt).balanceOf(address(this)) - initial;
        require(profit >= minProfit);
        _transfer(debt,owner,profit);
        require(Token(debt).balanceOf(address(this)) == initial);
        delete requestHash;
        phase = 0;
    }
    function executeOperation(address asset,uint256 amount,uint256 premium,address initiator,bytes calldata params) external returns (bool) {
        require(msg.sender == pool && initiator == address(this));
        require(phase == 1 && keccak256(params) == requestHash);
        Job memory j = abi.decode(params,(Job));
        require(asset == j.debt && amount == j.amount && block.number <= j.expiry);
        phase = 2;
        uint256 start = Token(j.collateral).balanceOf(address(this));
        _approve(asset,pool,0);
        _approve(asset,pool,amount);
        Lending(pool).liquidationCall(j.collateral,asset,j.user,amount,false);
        _approve(asset,pool,0);
        if (j.collateral != asset) {
            uint256 received = Token(j.collateral).balanceOf(address(this)) - start;
            _sell(j,received);
            require(Token(j.collateral).balanceOf(address(this)) == start);
        }
        require(Token(asset).balanceOf(address(this)) >= amount + premium + j.minimum);
        _approve(asset,pool,amount + premium);
        phase = 4;
        return true;
    }
    function _sell(Job memory j,uint256 quantity) internal {
        require(quantity > 0 && quantity <= uint256(type(int256).max));
        Venue v = Venue(j.venue);
        address a = v.token0();
        address b = v.token1();
        bool direction = a == j.collateral;
        require(direction ? b == j.debt : (b == j.collateral && a == j.debt));
        swapPool = j.venue;
        swapToken = j.collateral;
        remaining = quantity;
        phase = 3;
        v.swap(address(this),direction,int256(quantity),direction ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723970341),abi.encode(direction));
        require(remaining == 0 && phase == 2);
        delete swapPool;
        delete swapToken;
    }
    function uniswapV3SwapCallback(int256 d0,int256 d1,bytes calldata payload) external {
        require(msg.sender == swapPool && phase == 3);
        bool direction = abi.decode(payload,(bool));
        require(direction ? (d0 > 0 && d1 < 0) : (d1 > 0 && d0 < 0));
        uint256 due = uint256(direction ? d0 : d1);
        require(due == remaining);
        remaining = 0;
        phase = 2;
        _transfer(swapToken,msg.sender,due);
    }
    function _approve(address token,address spender,uint256 value) internal {
        (bool ok,bytes memory ret) = token.call(abi.encodeWithSelector(Token.approve.selector,spender,value));
        require(ok && (ret.length == 0 || abi.decode(ret,(bool))));
    }
    function _transfer(address token,address receiver,uint256 value) internal {
        (bool ok,bytes memory ret) = token.call(abi.encodeWithSelector(Token.transfer.selector,receiver,value));
        require(ok && (ret.length == 0 || abi.decode(ret,(bool))));
    }
}
