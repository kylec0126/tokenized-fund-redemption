// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title Minimal stablecoin used as the settlement asset in tests.
contract MockStable {
    string public constant name = "Mock USD";
    string public constant symbol = "mUSD";
    uint8 public constant decimals = 18;
    uint256 public totalSupply;
    mapping(address => uint256) public balanceOf;

    event Transfer(address indexed from, address indexed to, uint256 value);

    function mint(address to, uint256 amount) external {
        totalSupply += amount;
        balanceOf[to] += amount;
        emit Transfer(address(0), to, amount);
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        require(balanceOf[msg.sender] >= amount, "balance");
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        emit Transfer(msg.sender, to, amount);
        return true;
    }
}

interface IStable {
    function transfer(address to, uint256 amount) external returns (bool);
}

/// @title Escrowed redemption with horizon n (rule E_{h,n} in the paper).
/// @notice A request submitted while strike k-1 is the latest NAV is priced at
///         strike k (forward pricing), filled pro rata under a per-epoch gate,
///         paid an advance (1-h) * nav[k], and settled at strike k+n against
///         nav[k+n]. Shares stay outstanding until settlement (pari passu).
///         Identity/transfer compliance (ERC-3643) is out of scope here.
contract RedemptionEscrow {
    uint256 private constant WAD = 1e18;
    uint256 private constant BPS = 10_000;

    address public immutable admin;        // fund agent and NAV oracle (Tier 2)
    IStable public immutable stable;       // settlement asset
    uint256 public immutable holdbackBps;  // h, in basis points
    uint256 public immutable horizon;      // n, in strikes
    uint256 public immutable gateBps;      // q-bar, in basis points of shares

    uint256[] public nav;                  // nav[k]: NAV per share at strike k (WAD)
    mapping(address => uint256) public shares;
    uint256 public totalShares;

    mapping(uint256 => uint256) public requested; // shares requested in epoch k
    mapping(uint256 => uint256) public fillWad;   // pro rata fill ratio for epoch k

    enum State { Requested, Advanced, Settled }

    struct Request {
        address owner;
        uint128 amount;
        uint64 epoch;
        State state;
        uint256 filled;
        uint256 advance;
    }

    Request[] public requests;

    event NavPosted(uint256 indexed strike, uint256 navWad, uint256 fillWad);
    event RedeemRequested(uint256 indexed id, address indexed owner, uint256 amount, uint256 epoch);
    event AdvancePaid(uint256 indexed id, uint256 filled, uint256 returned, uint256 advance, uint256 escrowed);
    event Settled(uint256 indexed id, uint256 finalValue, uint256 topUp, uint256 unrecovered);

    modifier onlyAdmin() {
        require(msg.sender == admin, "admin");
        _;
    }

    constructor(IStable stable_, uint256 holdbackBps_, uint256 horizon_, uint256 gateBps_) {
        require(holdbackBps_ < BPS, "h");
        require(gateBps_ > 0 && gateBps_ <= BPS, "gate");
        admin = msg.sender;
        stable = stable_;
        holdbackBps = holdbackBps_;
        horizon = horizon_;
        gateBps = gateBps_;
        nav.push(WAD); // strike 0
    }

    function strikes() external view returns (uint256) {
        return nav.length;
    }

    /// @notice Test helper: issue fund shares (stands in for an ERC-3643 mint).
    function mintShares(address to, uint256 amount) external onlyAdmin {
        shares[to] += amount;
        totalShares += amount;
    }

    /// @notice Lock shares for redemption. Priced at the NEXT strike.
    function requestRedeem(uint256 amount) external returns (uint256 id) {
        require(amount <= type(uint128).max, "amount too large"); // stored as uint128
        require(amount > 0 && shares[msg.sender] >= amount, "shares");
        shares[msg.sender] -= amount;
        uint256 epoch = nav.length;
        requested[epoch] += amount;
        id = requests.length;
        requests.push(Request(msg.sender, uint128(amount), uint64(epoch), State.Requested, 0, 0));
        emit RedeemRequested(id, msg.sender, amount, epoch);
    }

    /// @notice Oracle posts the next NAV strike and fixes the gate's fill ratio.
    function postNav(uint256 navWad) external onlyAdmin {
        uint256 k = nav.length;
        nav.push(navWad);
        uint256 req = requested[k];
        uint256 fill = WAD;
        if (req > 0) {
            uint256 cap = (totalShares * gateBps) / BPS;
            fill = req <= cap ? WAD : (cap * WAD) / req;
            fillWad[k] = fill;
        }
        emit NavPosted(k, navWad, fill);
    }

    /// @notice Pay the advance (1-h) * nav[epoch] on filled shares; return unfilled shares.
    function claimAdvance(uint256 id) external {
        Request storage r = requests[id];
        require(r.owner == msg.sender, "owner");
        require(r.state == State.Requested, "state");
        require(nav.length > r.epoch, "not priced");

        uint256 filled = (uint256(r.amount) * fillWad[r.epoch]) / WAD;
        uint256 unfilled = uint256(r.amount) - filled;
        if (unfilled > 0) shares[msg.sender] += unfilled;

        uint256 gross = (filled * nav[r.epoch]) / WAD;
        uint256 advance = (gross * (BPS - holdbackBps)) / BPS;
        r.filled = filled;
        r.advance = advance;
        r.state = State.Advanced;

        require(stable.transfer(msg.sender, advance), "transfer");
        emit AdvancePaid(id, filled, unfilled, advance, gross - advance);
    }

    /// @notice True-up at strike epoch + n. Callable by anyone (keeper).
    function settle(uint256 id) external {
        Request storage r = requests[id];
        require(r.state == State.Advanced, "state");
        uint256 k = uint256(r.epoch) + horizon;
        require(nav.length > k, "horizon");

        uint256 finalValue = (r.filled * nav[k]) / WAD;
        r.state = State.Settled;
        totalShares -= r.filled;

        if (finalValue >= r.advance) {
            uint256 topUp = finalValue - r.advance;
            if (topUp > 0) require(stable.transfer(r.owner, topUp), "transfer");
            emit Settled(id, finalValue, topUp, 0);
        } else {
            // Overpayment the escrow could not absorb: only possible if h < h_n.
            emit Settled(id, finalValue, 0, r.advance - finalValue);
        }
    }
}
