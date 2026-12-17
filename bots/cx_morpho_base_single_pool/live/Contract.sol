pragma solidity 0.8.24;

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

interface IERC20 {
    function balanceOf(address account) external view returns (uint256);
    function approve(address spender,uint256 amount) external returns (bool);
    function transfer(address recipient,uint256 amount) external returns (bool);
}
interface IMorpho {
    function flashLoan(address token,uint256 assets,bytes calldata data) external;
    function liquidate(MarketParams calldata params,address borrower,uint256 seizedAssets,uint256 repaidShares,bytes calldata data) external returns (uint256,uint256);
}
interface IV3 {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address recipient,bool zeroForOne,int256 amountSpecified,uint160 sqrtPriceLimitX96,bytes calldata data) external returns (int256,int256);
}

contract SinglePoolLiquidator {
    address private owner;
    address private morpho;
    address private activePool;
    address private activeToken;
    uint256 private remaining;
    bytes32 private pending;
    uint256 private phase;

    struct Plan {
        MarketParams params;
        address borrower;
        address pool;
        uint256 shares;
    }

    constructor(address owner_,address morpho_) {
        require(owner_!=address(0) && morpho_.code.length!=0);
        owner=owner_;
        morpho=morpho_;
    }

    function run(MarketParams calldata params,address borrower,address pool,uint256 shares,uint256 assets,uint256 minProfit,uint256 expiry) external returns (uint256 profit,uint256 gasUsed) {
        require(msg.sender == owner);
        uint256 start=gasleft();
        require(phase==0 && block.number<=expiry && minProfit>0 && shares>0 && assets>0);
        require(params.loanToken!=params.collateralToken && borrower!=address(0));
        IERC20 loan=IERC20(params.loanToken);
        uint256 beforeBalance=loan.balanceOf(address(this));
        bytes memory payload=abi.encode(Plan(params,borrower,pool,shares));
        pending=keccak256(abi.encode(assets,payload));
        phase=1;
        IMorpho(morpho).flashLoan(params.loanToken,assets,payload);
        require(phase==3 && pending==bytes32(0));
        require(loan.approve(morpho,0));
        profit=loan.balanceOf(address(this))-beforeBalance;
        require(profit>=minProfit);
        require(loan.transfer(owner,profit));
        require(loan.balanceOf(address(this))==beforeBalance);
        phase=0;
        gasUsed=start-gasleft();
    }

    function onMorphoFlashLoan(uint256 assets,bytes calldata payload) external {
        require(msg.sender == morpho);
        require(phase==1 && pending==keccak256(abi.encode(assets,payload)));
        pending=bytes32(0);
        phase=2;
        Plan memory plan=abi.decode(payload,(Plan));
        IERC20 loan=IERC20(plan.params.loanToken);
        IERC20 collateral=IERC20(plan.params.collateralToken);
        uint256 prior=collateral.balanceOf(address(this));
        require(loan.approve(morpho,0));
        require(loan.approve(morpho,assets));
        (uint256 seized,uint256 repaid)=IMorpho(morpho).liquidate(plan.params,plan.borrower,0,plan.shares,bytes(''));
        require(repaid<=assets && seized>0 && collateral.balanceOf(address(this))-prior==seized);
        sell(plan,seized);
        require(collateral.balanceOf(address(this))==prior);
        require(loan.approve(morpho,0));
        require(loan.approve(morpho,assets));
        phase=3;
    }

    function sell(Plan memory plan,uint256 amount) private {
        IV3 pool=IV3(plan.pool);
        address token=plan.params.collateralToken;
        bool zeroForOne=pool.token0()==token;
        require((zeroForOne ? pool.token1() : pool.token0())==plan.params.loanToken);
        require((zeroForOne ? pool.token0() : pool.token1())==token);
        require(amount<=uint256(type(int256).max));
        activePool=plan.pool;
        activeToken=token;
        remaining=amount;
        pool.swap(address(this),zeroForOne,int256(amount),zeroForOne ? uint160(4295128740) : uint160(1461446703485210103287273052203988822378723970341),bytes(''));
        require(remaining==0);
        activePool=address(0);
        activeToken=address(0);
    }

    function uniswapV3SwapCallback(int256 amount0,int256 amount1,bytes calldata) external {
        require(msg.sender == activePool && activePool!=address(0));
        require(phase==2 && remaining>0);
        bool first=IV3(msg.sender).token0()==activeToken;
        int256 owed=first ? amount0 : amount1;
        require(owed>0 && (first ? amount1 : amount0)<0 && uint256(owed)==remaining);
        remaining=0;
        require(IERC20(activeToken).transfer(msg.sender,uint256(owed)));
    }
}
