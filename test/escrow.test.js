// Runs 18 checks on an in-process Hardhat network: the 17 from Appendix E (T1-T6),
// plus a uint128 bound on redemption requests (T7). Run: npm test
const fs = require("fs");
const path = require("path");
const solc = require("solc");
const { ethers } = require("ethers");
const hre = require("hardhat");

const E = (x) => ethers.parseUnits(String(x), 18);
const F = (x) => ethers.formatUnits(x, 18);

function compile() {
  const file = "RedemptionEscrow.sol";
  const content = fs.readFileSync(path.join(__dirname, "..", "contracts", file), "utf8");
  const out = JSON.parse(solc.compile(JSON.stringify({
    language: "Solidity",
    sources: { [file]: { content } },
    settings: { outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } },
  })));
  const errors = (out.errors || []).filter((e) => e.severity === "error");
  if (errors.length) throw new Error(errors.map((e) => e.formattedMessage).join("\n"));
  return out.contracts[file];
}

async function main() {
  const C = compile();
  const provider = new ethers.BrowserProvider(hre.network.provider, undefined, { cacheTimeout: -1 });
  const [admin, a, b] = await Promise.all([0, 1, 2].map((i) => provider.getSigner(i)));
  let failed = 0, total = 0;
  const check = (name, pass, detail = "") => {
    total++; if (!pass) failed++;
    console.log(`${pass ? "PASS" : "FAIL"}  ${name}${detail ? `  [${detail}]` : ""}`);
  };
  const run = async (p) => (await p).wait();
  // Passes only if the call reverts with the expected reason.
  const reverts = async (name, call, reason) => {
    let got = "no revert";
    try { await run(call()); } catch (e) { got = String(e.reason || e.shortMessage || e.message); }
    check(name, got.includes(reason), got.includes(reason) ? `reverts: ${reason}` : got);
  };
  const deploy = async (h, n, gate) => {
    const make = async (c, ...args) => {
      const x = await new ethers.ContractFactory(c.abi, c.evm.bytecode.object, admin).deploy(...args);
      return x.waitForDeployment();
    };
    const st = await make(C.MockStable);
    const es = await make(C.RedemptionEscrow, st.target, h, n, gate);
    await run(st.mint(es.target, E(1000000)));
    return { st, es };
  };
  const unrecovered = (es, rc) => F(rc.logs.map((l) => es.interface.parseLog(l)).find((x) => x && x.name === "Settled").args[3]);

  { // T1: low state, h = h*, n = 1
    const { st, es } = await deploy(1112, 1, 500);
    await run(es.mintShares(a.address, E(1000)));
    await run(es.connect(a).requestRedeem(E(40)));
    await run(es.postNav(E("0.9")));
    await run(es.connect(a).claimAdvance(0));
    const adv = F(await st.balanceOf(a.address));
    await run(es.postNav(E("0.85")));
    await run(es.settle(0));
    const fin = F(await st.balanceOf(a.address));
    check("T1  advance = 40 * 0.9 * (1 - h)", adv === "31.9968", adv);
    check("T1  settles at 40 * nav[2]", fin === "34.0", fin);
    check("T1  outstanding shares fall by the filled amount", (await es.totalShares()) === E(960));
  }
  { // T2: gate binds (100 requested, cap 50)
    const { es } = await deploy(1112, 1, 500);
    await run(es.mintShares(a.address, E(500))); await run(es.mintShares(b.address, E(500)));
    await run(es.connect(a).requestRedeem(E(60))); await run(es.connect(b).requestRedeem(E(40)));
    await run(es.postNav(E(1)));
    await run(es.connect(a).claimAdvance(0)); await run(es.connect(b).claimAdvance(1));
    const sa = await es.shares(a.address), sb = await es.shares(b.address);
    check("T2  50% pro rata fill, unfilled shares returned", sa === E(470) && sb === E(480), `${F(sa)} / ${F(sb)}`);
    check("T2  held shares + filled claims = outstanding shares", (await es.totalShares()) === sa + sb + E(50));
  }
  { // T3: holdback below h_1
    const { es } = await deploy(200, 1, 500);
    await run(es.mintShares(a.address, E(1000)));
    await run(es.connect(a).requestRedeem(E(40)));
    await run(es.postNav(E("0.9"))); await run(es.connect(a).claimAdvance(0));
    await run(es.postNav(E("0.8")));
    const u = unrecovered(es, await run(es.settle(0)));
    check("T3  holdback too small: shortfall recorded", u === "3.28", u);
  }
  { // T4: access control and state machine
    const { es } = await deploy(1112, 1, 500);
    await run(es.mintShares(a.address, E(100)));
    await reverts("T4a non-admin cannot post NAV", () => es.connect(a).postNav(E(1)), "admin");
    await reverts("T4b non-admin cannot mint shares", () => es.connect(a).mintShares(a.address, E(1)), "admin");
    await reverts("T4c cannot redeem more than held", () => es.connect(a).requestRedeem(E(101)), "shares");
    await run(es.connect(a).requestRedeem(E(10)));
    await reverts("T4d cannot claim before pricing", () => es.connect(a).claimAdvance(0), "not priced");
    await run(es.postNav(E(1)));
    await reverts("T4e only the requester can claim", () => es.connect(b).claimAdvance(0), "owner");
    await run(es.connect(a).claimAdvance(0));
    await reverts("T4f cannot claim twice", () => es.connect(a).claimAdvance(0), "state");
    await reverts("T4g cannot settle before the horizon", () => es.settle(0), "horizon");
    await run(es.postNav(E(1))); await run(es.settle(0));
    await reverts("T4h cannot settle twice", () => es.settle(0), "state");
  }
  { // T5: wrong NAV at the pricing strike
    const { es } = await deploy(1112, 1, 500);
    await run(es.mintShares(a.address, E(1000)));
    await run(es.connect(a).requestRedeem(E(40)));
    await run(es.postNav(E("1.2"))); await run(es.connect(a).claimAdvance(0));
    await run(es.postNav(E("0.85")));
    const u = unrecovered(es, await run(es.settle(0)));
    check("T5  wrong oracle NAV: loss the contract cannot detect", u === "8.6624", u);
  }
  { // T6: high state, n = 2
    const { st, es } = await deploy(1112, 2, 500);
    await run(es.mintShares(a.address, E(1000)));
    await run(es.connect(a).requestRedeem(E(40)));
    await run(es.postNav(E("1.1"))); await run(es.connect(a).claimAdvance(0));
    await run(es.postNav(E("1.15")));
    await reverts("T6  n = 2 blocks settlement after one strike", () => es.settle(0), "horizon");
    await run(es.postNav(E("1.175"))); await run(es.settle(0));
    const fin = F(await st.balanceOf(a.address));
    check("T6  top-up pays 40 * nav[3] in total", fin === "47.0", fin);
  }
  { // T7: requests are stored as uint128, so larger amounts must not be truncated
    const { es } = await deploy(1112, 1, 500);
    const tooLarge = 2n ** 128n; // type(uint128).max + 1
    await run(es.mintShares(a.address, tooLarge));
    await reverts("T7  cannot request more than uint128 max", () => es.connect(a).requestRedeem(tooLarge), "amount too large");
  }
  console.log(`\n${total - failed}/${total} passed`);
  process.exit(failed ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(1); });
