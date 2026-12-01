const { finalizeAfterReview } = require('./helpers/settlement');
const { deployActive } = require('./helpers/deploy');
const { parseUSDC: parseUSDCAmount } = require("../scripts/lib/usdc");
const { time, expectEvent } = require("../scripts/test-helpers.cjs");

const AGIJobManager = artifacts.require("AGIJobManager");
const ENSJobPages = artifacts.require("ENSJobPages");
const MockENSRegistry = artifacts.require("MockENSRegistry");
const MockNameWrapper = artifacts.require("MockNameWrapper");
const MockPublicResolver = artifacts.require("MockPublicResolver");
const MockHookCaller = artifacts.require("MockHookCaller");
const MockENSJobPages = artifacts.require("MockENSJobPages");
const MockERC20 = artifacts.require("MockERC20");
const MockERC721 = artifacts.require("MockERC721");
const RevertingENSRegistry = artifacts.require("RevertingENSRegistry");
const GasBurnerENS = artifacts.require("GasBurnerENS");

const { buildInitConfig } = require("./helpers/deploy");
const { namehash } = require("./helpers/ens");
const { expectCustomError } = require("./helpers/errors");

contract("ENS ABI compatibility + URI path", (accounts) => {
  const [owner, employer, agent] = accounts;
  const ZERO32 = "0x" + "00".repeat(32);

  async function deployManager(token, ens, wrapper) {
    return deployActive(AGIJobManager,
      ...buildInitConfig(owner,
        token.address,
        "",
        ens.address,
        wrapper.address,
        ZERO32,
        ZERO32,
        ZERO32,
        ZERO32,
        ZERO32,
        ZERO32
      ),
      { from: owner }
    );
  }

  async function seedSimpleJob(manager, token, nft) {
    await manager.addAGIType(nft.address, 60, { from: owner });
    await nft.mint(agent, { from: owner });
    await manager.addAdditionalAgent(agent, { from: owner });

    const payout = parseUSDCAmount("5");
    await token.mint(employer, payout, { from: owner });
    await token.approve(manager.address, payout, { from: employer });

    await manager.createJob("ipfs://spec.json", payout, 1, "details", { from: employer });
    await token.mint(agent, parseUSDCAmount("2"), { from: owner });
    await token.approve(manager.address, parseUSDCAmount("2"), { from: agent });
    await manager.applyForJob(0, "agent", [], { from: agent });
    await manager.requestJobCompletion(0, "ipfs://completion.json", { from: agent });
    const reviewPeriod = await manager.completionReviewPeriod();
    await time.increase(reviewPeriod.addn(1));
  }

  it("matches required selectors, calldata size, and string ABI shape", async () => {
    const expectedHandleSelector = "0x1f76f7a2";
    const expectedJobUriSelector = "0x751809b4";

    const actualHandleSelector = web3.utils.keccak256("handleHook(uint8,uint256)").slice(0, 10);
    const actualJobUriSelector = web3.utils.keccak256("jobEnsURI(uint256)").slice(0, 10);
    assert.equal(actualHandleSelector, expectedHandleSelector);
    assert.equal(actualJobUriSelector, expectedJobUriSelector);

    const handleAbiEntry = ENSJobPages.abi.find(
      (entry) => entry.type === "function" && entry.name === "handleHook"
    );
    const jobUriAbiEntry = ENSJobPages.abi.find(
      (entry) => entry.type === "function" && entry.name === "jobEnsURI"
    );
    assert.ok(handleAbiEntry, "ENSJobPages ABI must include handleHook");
    assert.ok(jobUriAbiEntry, "ENSJobPages ABI must include jobEnsURI");
    assert.equal(handleAbiEntry.inputs.length, 2, "handleHook arity mismatch");
    assert.equal(handleAbiEntry.inputs[0].type, "uint8", "handleHook first arg must be uint8");
    assert.equal(handleAbiEntry.inputs[1].type, "uint256", "handleHook second arg must be uint256");
    assert.equal(jobUriAbiEntry.inputs.length, 1, "jobEnsURI arity mismatch");
    assert.equal(jobUriAbiEntry.inputs[0].type, "uint256", "jobEnsURI argument must be uint256");

    const handleCalldata = web3.eth.abi.encodeFunctionCall(
      {
        name: "handleHook",
        type: "function",
        inputs: [
          { type: "uint8", name: "hook" },
          { type: "uint256", name: "jobId" },
        ],
      },
      ["0", "123"]
    );
    const jobUriCalldata = web3.eth.abi.encodeFunctionCall(
      {
        name: "jobEnsURI",
        type: "function",
        inputs: [{ type: "uint256", name: "jobId" }],
      },
      ["123"]
    );

    assert.equal((handleCalldata.length - 2) / 2, 0x44, "handleHook calldata should be 0x44 bytes");
    assert.equal((jobUriCalldata.length - 2) / 2, 0x24, "jobEnsURI calldata should be 0x24 bytes");

    const ens = await MockENSRegistry.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const caller = await MockHookCaller.new({ from: owner });
    const rootName = "jobs.agi.eth";
    const rootNode = namehash(rootName);

    const pages = await ENSJobPages.new(ens.address, wrapper.address, resolver.address, rootNode, rootName, owner, {
      from: owner,
    });
    await pages.setJobManager(caller.address, { from: owner });
    await ens.setOwner(rootNode, pages.address, { from: owner });

    const rawHook = await caller.callHandleHookRaw44.call(pages.address, 0, 123, { from: owner });
    assert.equal(rawHook, true, "raw 0x44 calldata hook call should succeed");

    const hookReceipt = await caller.callHandleHookRaw44(pages.address, 0, 123, { from: owner });
    await expectEvent.inTransaction(hookReceipt.tx, pages, "ENSHookSkipped", {
      hook: "0",
      jobId: "123",
      reason: web3.utils.padRight(web3.utils.asciiToHex("UNKNOWN_HOOK"), 64),
    });

    const uriRawCall = await caller.staticcallJobEnsURIRaw24.call(pages.address, 123, { from: owner });
    assert.equal(uriRawCall.success, true, "raw 0x24 calldata staticcall should succeed");
    assert.equal((uriRawCall.returndata.length - 2) / 2, 96, "expected bounded ABI return length");

    const raw = uriRawCall.returndata;
    const offsetWord = web3.utils.toBN("0x" + raw.slice(2, 66));
    const stringLenWord = web3.utils.toBN("0x" + raw.slice(66, 130));
    const decoded = web3.eth.abi.decodeParameter("string", raw);
    assert.equal(offsetWord.toString(), "32", "ABI offset should be 32 for single string return");
    assert.equal(stringLenWord.toString(), decoded.length.toString(), "ABI string length word should match");
    assert.equal(decoded, "ens://agijob123.jobs.agi.eth");
    assert.isAtMost(decoded.length, 1024, "ENS URI should stay within AGIJobManager bounds");
  });


  it("keeps hook call non-reverting and observable when hook internals revert", async () => {
    const ens = await MockENSRegistry.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const caller = await MockHookCaller.new({ from: owner });
    const rootName = "jobs.agi.eth";
    const rootNode = namehash(rootName);

    const pages = await ENSJobPages.new(ens.address, wrapper.address, resolver.address, rootNode, rootName, owner, {
      from: owner,
    });
    await pages.setJobManager(caller.address, { from: owner });
    await ens.setOwner(rootNode, pages.address, { from: owner });

    const ok = await caller.callHandleHookRaw44.call(pages.address, 1, 77, { from: owner });
    assert.equal(ok, true, "hook should not revert even when inner operations revert");

    const receipt = await caller.callHandleHookRaw44(pages.address, 1, 77, { from: owner });
    await expectEvent.inTransaction(receipt.tx, pages, "ENSHookSkipped", {
      hook: "1",
      jobId: "77",
      reason: web3.utils.padRight(web3.utils.asciiToHex("HOOK_REVERTED"), 64),
    });
    await expectEvent.inTransaction(receipt.tx, pages, "ENSHookProcessed", {
      hook: "1",
      jobId: "77",
      configured: true,
      success: false,
    });
  });

  it("treats gas-griefing ENS owner() reads as not-configured without reverting", async () => {
    const gasBurnerEns = await GasBurnerENS.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const caller = await MockHookCaller.new({ from: owner });
    const rootName = "jobs.agi.eth";
    const rootNode = namehash(rootName);

    const pages = await ENSJobPages.new(gasBurnerEns.address, wrapper.address, resolver.address, rootNode, rootName, owner, {
      from: owner,
    });
    await pages.setJobManager(caller.address, { from: owner });

    const ok = await caller.callHandleHookRaw44.call(pages.address, 1, 9, { from: owner });
    assert.equal(ok, true, "hook entrypoint should remain non-reverting under ENS gas griefing");

    const receipt = await caller.callHandleHookRaw44(pages.address, 1, 9, { from: owner });
    await expectEvent.inTransaction(receipt.tx, pages, "ENSHookSkipped", {
      hook: "1",
      jobId: "9",
      reason: web3.utils.padRight(web3.utils.asciiToHex("NOT_CONFIGURED"), 64),
    });
  });

  it("marks hook as skipped when ENS registry owner() reverts", async () => {
    const revertingEns = await RevertingENSRegistry.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const caller = await MockHookCaller.new({ from: owner });
    const rootName = "jobs.agi.eth";
    const rootNode = namehash(rootName);

    const pages = await ENSJobPages.new(revertingEns.address, wrapper.address, resolver.address, rootNode, rootName, owner, {
      from: owner,
    });
    await pages.setJobManager(caller.address, { from: owner });
    await revertingEns.setRevertOwner(true, { from: owner });

    const hookReceipt = await caller.callHandleHook(pages.address, 1, 1, { from: owner });
    await expectEvent.inTransaction(hookReceipt.tx, pages, "ENSHookSkipped", {
      hook: "1",
      jobId: "1",
      reason: web3.utils.padRight(web3.utils.asciiToHex("NOT_CONFIGURED"), 64),
    });
    await expectEvent.inTransaction(hookReceipt.tx, pages, "ENSHookProcessed", {
      hook: "1",
      jobId: "1",
      configured: false,
      success: false,
    });
  });



  it("fails closed for unauthorized subname creation while AGIJobManager remains live", async () => {
    const token = await MockERC20.new({ from: owner });
    const ens = await MockENSRegistry.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const manager = await deployManager(token, ens, wrapper);

    const rootName = "jobs.agi.eth";
    const rootNode = namehash(rootName);
    const pages = await ENSJobPages.new(ens.address, wrapper.address, resolver.address, rootNode, rootName, {
      from: owner,
    });
    await pages.setJobManager(manager.address, { from: owner });
    await manager.setEnsJobPages(pages.address, { from: owner });

    // Neither wrapped nor unwrapped ownership is delegated to ENSJobPages.
    await ens.setOwner(rootNode, employer, { from: owner });

    const payout = web3.utils.toWei("1");
    await token.mint(employer, payout, { from: owner });
    await token.approve(manager.address, payout, { from: employer });

    const tx = await manager.createJob("ipfs://spec.json", payout, 60, "details", { from: employer });
    assert.equal(tx.logs[0].event, "JobCreated", "AGI job creation must not be bricked by ENS hook failures");
  });

  it("enforces wrapped-root authorization for direct create and supports operator approvals", async () => {
    const ens = await MockENSRegistry.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const rootName = "jobs.agi.eth";
    const rootNode = namehash(rootName);

    const pages = await ENSJobPages.new(ens.address, wrapper.address, resolver.address, rootNode, rootName, {
      from: owner,
    });

    await ens.setOwner(rootNode, wrapper.address, { from: owner });
    await wrapper.setOwner(web3.utils.toBN(rootNode), employer, { from: owner });

    await expectCustomError(
      pages.createJobPage.call(222, employer, "ipfs://spec", { from: owner }),
      "ENSNotAuthorized"
    );

    await wrapper.setApprovalForAll(pages.address, true, { from: employer });
    await pages.createJobPage(222, employer, "ipfs://spec", { from: owner });

    const labelHash = web3.utils.keccak256("job-222");
    const node = web3.utils.soliditySha3({ type: "bytes32", value: rootNode }, { type: "bytes32", value: labelHash });
    assert.equal(
      await wrapper.ownerOf(web3.utils.toBN(node)),
      pages.address,
      "wrapped subname should be minted once authorization is provided"
    );
  });

  it("uses ENS job URI for completion NFT when enabled", async () => {
    const token = await MockERC20.new({ from: owner });
    const ens = await MockENSRegistry.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const nft = await MockERC721.new({ from: owner });
    const manager = await deployManager(token, ens, wrapper);
    const pages = await MockENSJobPages.new({ from: owner });

    await manager.setEnsJobPages(pages.address, { from: owner });
    await manager.setUseEnsJobTokenURI(true, { from: owner });

    await seedSimpleJob(manager, token, nft);
    await manager.acceptJob(0, { from: employer });

    const uri = await manager.tokenURI(0);
    assert.equal(uri, "ens://job-0.alpha.jobs.agi.eth");
    assert.isAtMost(uri.length, 1024, "ENS URI should stay within AGIJobManager bounds");
  });

  it("uses real ENSJobPages.jobEnsURI on completion NFT staticcall path", async () => {
    const token = await MockERC20.new({ from: owner });
    const ens = await MockENSRegistry.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const nft = await MockERC721.new({ from: owner });
    const rootName = "jobs.mainnet-ready.agi.eth";
    const rootNode = namehash(rootName);

    const manager = await deployActive(AGIJobManager,
      ...buildInitConfig(owner,
        token.address,
        "",
        ens.address,
        wrapper.address,
        ZERO32,
        ZERO32,
        ZERO32,
        ZERO32,
        ZERO32,
        ZERO32
      ),
      { from: owner }
    );
    const pages = await ENSJobPages.new(ens.address, wrapper.address, resolver.address, rootNode, rootName, owner, {
      from: owner,
    });
    await pages.setJobManager(manager.address, { from: owner });
    await ens.setOwner(rootNode, pages.address, { from: owner });

    await manager.setEnsJobPages(pages.address, { from: owner });
    await manager.setUseEnsJobTokenURI(true, { from: owner });

    await seedSimpleJob(manager, token, nft);
    await manager.acceptJob(0, { from: employer });

    const uri = await manager.tokenURI(0);
    assert.equal(uri, `ens://agijob0.${rootName}`);
    assert.isAtMost(uri.length, 1024, "ENS URI should stay within AGIJobManager bounds");
  });

  it("keeps AGI job creation live when ENSJobPages is present but unconfigured", async () => {
    const token = await MockERC20.new({ from: owner });
    const ens = await MockENSRegistry.new({ from: owner });
    const wrapper = await MockNameWrapper.new({ from: owner });
    const resolver = await MockPublicResolver.new({ from: owner });
    const manager = await deployManager(token, ens, wrapper);

    const rootName = "jobs.agi.eth";
    const rootNode = namehash(rootName);
    const pages = await ENSJobPages.new(ens.address, wrapper.address, resolver.address, rootNode, rootName, owner, {
      from: owner,
    });
    await pages.setJobManager(manager.address, { from: owner });
    await manager.setEnsJobPages(pages.address, { from: owner });

    const payout = parseUSDCAmount("1");
    await token.mint(employer, payout, { from: owner });
    await token.approve(manager.address, payout, { from: employer });

    const tx = await manager.createJob("ipfs://spec.json", payout, 60, "details", { from: employer });
    assert.equal(tx.logs[0].event, "JobCreated");
  });
});
