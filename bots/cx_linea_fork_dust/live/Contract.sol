// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface Token {
    function balanceOf(address) external view returns (uint256);
    function transfer(address,uint256) external returns (bool);
    function approve(address,uint256) external returns (bool);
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
contract LineaForkDust {
    address public owner;
    address constant WETH = address(bytes20(hex"e5d7c2a44ffddf6b295a15c148167daaaf5cf34f"));
    address activePool;
    address activeVenue;
    address collateral;
    address borrower;
    uint256 principal;
    uint256 startDebt;
    uint256 startColl;
    uint256 swapLimit;
    uint256 stage;

    constructor(address owner_) {
        require(owner_ != address(0));
        owner = owner_;
    }

    function run(address pool,address venue,address coll,address user,uint256 amount,uint256 minProfit) external returns (uint256 profit) {
        require(msg.sender == owner);
        require(block.chainid == 59144 && stage == 0);
        require(uint160(pool) >> 136 == 0xc6ff96);
        require(pool.code.length != 0 && venue.code.length != 0 && coll.code.length != 0);
        require(user != address(0) && coll != WETH && amount > 0 && minProfit > 0);
        address a = Venue(venue).token0();
        address b = Venue(venue).token1();
        require((a == coll && b == WETH) || (a == WETH && b == coll));
        activePool = pool;
        activeVenue = venue;
        collateral = coll;
        borrower = user;
        principal = amount;
        startDebt = Token(WETH).balanceOf(address(this));
        startColl = Token(coll).balanceOf(address(this));
        require(startDebt == 0 && startColl == 0);
        stage = 1;
        Lending(pool).flashLoanSimple(address(this),WETH,amount,bytes(""),0);
        require(stage == 4);
        require(Token(WETH).approve(pool,0));
        require(Token(coll).balanceOf(address(this)) == startColl);
        profit = Token(WETH).balanceOf(address(this)) - startDebt;
        require(profit >= minProfit);
        uint256 beforeOwner = Token(WETH).balanceOf(owner);
        require(Token(WETH).transfer(owner,profit));
        require(Token(WETH).balanceOf(owner) == beforeOwner + profit);
        require(Token(WETH).balanceOf(address(this)) == startDebt);
        delete activePool;
        delete activeVenue;
        delete collateral;
        delete borrower;
        delete principal;
        delete swapLimit;
        stage = 0;
    }

    function executeOperation(address asset,uint256 amount,uint256 premium,address initiator,bytes calldata) external returns (bool) {
        require(msg.sender == activePool && stage == 1);
        require(initiator == address(this) && asset == WETH && amount == principal);
        require(Token(WETH).balanceOf(address(this)) == startDebt + amount);
        stage = 2;
        require(Token(WETH).approve(activePool,amount));
        Lending(activePool).liquidationCall(collateral,WETH,borrower,amount,false);
        require(Token(WETH).approve(activePool,0));
        uint256 seized = Token(collateral).balanceOf(address(this)) - startColl;
        require(seized > 0 && seized <= uint256(type(int256).max));
        bool zeroForOne = Venue(activeVenue).token0() == collateral;
        swapLimit = seized;
        stage = 3;
        Venue(activeVenue).swap(address(this),zeroForOne,int256(seized),zeroForOne ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723970341),bytes(""));
        require(stage == 4 && swapLimit == 0);
        require(Token(collateral).balanceOf(address(this)) == startColl);
        require(Token(WETH).balanceOf(address(this)) > startDebt + amount + premium);
        require(Token(WETH).approve(activePool,amount + premium));
        return true;
    }

    function uniswapV3SwapCallback(int256 delta0,int256 delta1,bytes calldata) external {
        require(msg.sender == activeVenue && stage == 3);
        bool zeroForOne = Venue(activeVenue).token0() == collateral;
        int256 due = zeroForOne ? delta0 : delta1;
        int256 received = zeroForOne ? delta1 : delta0;
        require(due > 0 && received < 0 && uint256(due) == swapLimit);
        stage = 4;
        swapLimit = 0;
        require(Token(collateral).transfer(activeVenue,uint256(due)));
    }
}
