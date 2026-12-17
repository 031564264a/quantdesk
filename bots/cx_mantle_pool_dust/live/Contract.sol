pragma solidity 0.8.24;

interface Token {
    function balanceOf(address a) external view returns (uint256);
    function approve(address a,uint256 n) external returns (bool);
    function transfer(address a,uint256 n) external returns (bool);
}
interface Lending {
    function flashLoanSimple(address receiver,address asset,uint256 amount,bytes calldata params,uint16 referral) external;
    function liquidationCall(address collateral,address debt,address borrower,uint256 amount,bool receiveAToken) external;
}
interface Venue {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address recipient,bool direction,int256 amount,uint160 limit,bytes calldata extra) external returns (int256,int256);
}
contract MantlePoolDust {
    address public owner;
    address public pool;
    bytes32 private active;
    address private venue;
    address private input;
    uint256 private allowanceLeft;
    struct Plan { address user; address collateral; address debt; address dex; uint256 amount; }
    constructor(address owner_,address pool_) {
        require(owner_ != address(0) && pool_ != address(0));
        owner = owner_;
        pool = pool_;
    }
    function run(address user,address collateral,address debt,address dex,uint256 amount,uint256 minProfit,uint256 deadline) external returns (uint256 profit) {
        require(msg.sender == owner);
        require(block.timestamp <= deadline && active == bytes32(0));
        require(amount > 0 && minProfit > 0 && user != address(0));
        require((collateral == debt) == (dex == address(0)));
        uint256 beforeDebt = Token(debt).balanceOf(address(this));
        bytes memory params = abi.encode(Plan(user,collateral,debt,dex,amount));
        active = keccak256(params);
        Lending(pool).flashLoanSimple(address(this),debt,amount,params,0);
        require(active == bytes32(uint256(1)));
        active = bytes32(0);
        require(Token(debt).approve(pool,0));
        profit = Token(debt).balanceOf(address(this)) - beforeDebt;
        require(profit >= minProfit);
        require(Token(debt).transfer(owner,profit));
        require(Token(debt).balanceOf(address(this)) == beforeDebt);
    }
    function executeOperation(address asset,uint256 amount,uint256 premium,address initiator,bytes calldata params) external returns (bool) {
        require(msg.sender == pool && initiator == address(this));
        require(active == keccak256(params) && active != bytes32(0));
        active = bytes32(uint256(2));
        Plan memory p = abi.decode(params,(Plan));
        require(asset == p.debt && amount == p.amount);
        uint256 old = Token(p.collateral).balanceOf(address(this));
        require(Token(asset).approve(pool,0));
        require(Token(asset).approve(pool,amount));
        Lending(pool).liquidationCall(p.collateral,asset,p.user,amount,false);
        if (p.collateral != asset) {
            uint256 received = Token(p.collateral).balanceOf(address(this)) - old;
            _sell(p,received);
            require(Token(p.collateral).balanceOf(address(this)) == old);
        }
        require(Token(asset).approve(pool,0));
        require(Token(asset).approve(pool,amount + premium));
        active = bytes32(uint256(1));
        return true;
    }
    function _sell(Plan memory p,uint256 n) private {
        require(n > 0 && n <= uint256(type(int256).max));
        address t0 = Venue(p.dex).token0();
        address t1 = Venue(p.dex).token1();
        bool direction = t0 == p.collateral;
        require(direction ? t1 == p.debt : (t1 == p.collateral && t0 == p.debt));
        venue = p.dex;
        input = p.collateral;
        allowanceLeft = n;
        Venue(p.dex).swap(address(this),direction,int256(n),direction ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723970341),abi.encode(direction));
        require(allowanceLeft == 0);
        venue = address(0);
        input = address(0);
    }
    function uniswapV3SwapCallback(int256 x,int256 y,bytes calldata extra) external {
        require(msg.sender == venue && venue != address(0));
        require(active == bytes32(uint256(2)));
        bool direction = abi.decode(extra,(bool));
        int256 due = direction ? x : y;
        require(due > 0 && (direction ? y : x) < 0);
        require(uint256(due) == allowanceLeft);
        allowanceLeft = 0;
        require(Token(input).transfer(msg.sender,uint256(due)));
    }
}
