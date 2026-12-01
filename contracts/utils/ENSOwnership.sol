// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

import "@openzeppelin/contracts/utils/cryptography/MerkleProof.sol";
import "./EnsLabelUtils.sol";

library ENSOwnership {
    // Legacy note: keep this library limited to deterministic ownership checks used by
    // AGIJobManager routing (`verifyENSOwnership` + `verifyMerkleOwnership`).
    // The old aggregate helper (`verifyOwnership`) is intentionally not present to avoid
    // ambiguous routing paths between ENS and Merkle verification.
    // Keep a fixed staticcall cap: enough for normal ENS stack reads while bounding griefing surface.
    uint256 private constant ENS_STATICCALL_GAS_LIMIT = 80_000;
    bytes4 private constant OWNER_OF_SELECTOR = 0x6352211e;
    bytes4 private constant OWNER_SELECTOR = bytes4(keccak256("owner(bytes32)"));
    bytes4 private constant GET_APPROVED_SELECTOR = 0x081812fc;
    bytes4 private constant IS_APPROVED_FOR_ALL_SELECTOR = 0xe985e9c5;
    bytes4 private constant RESOLVER_SELECTOR = 0x0178b8bf;
    bytes4 private constant ADDR_SELECTOR = 0x3b3b57de;

    function _verifyByRoot(
        address ensAddress,
        address nameWrapperAddress,
        address claimant,
        string memory subdomain,
        bytes32 rootNode
    ) private view returns (bool) {
        if (rootNode == bytes32(0)) return false;
        bytes32 subnode = keccak256(abi.encodePacked(rootNode, keccak256(bytes(subdomain))));
        if (_verifyNameWrapperOwnership(ensAddress, nameWrapperAddress, claimant, subnode)) {
            return true;
        }
        return _verifyResolverOwnership(ensAddress, nameWrapperAddress, claimant, subnode);
    }
    function verifyENSOwnership(
        address ensAddress,
        address nameWrapperAddress,
        address claimant,
        string memory subdomain,
        bytes32 rootNode
    ) external view returns (bool) {
        EnsLabelUtils.requireValidLabel(subdomain);
        if (rootNode == bytes32(0)) return false;
        bytes32 subnode = keccak256(abi.encodePacked(rootNode, keccak256(bytes(subdomain))));
        if (_verifyNameWrapperOwnership(ensAddress, nameWrapperAddress, claimant, subnode)) {
            return true;
        }
        return _verifyResolverOwnership(ensAddress, nameWrapperAddress, claimant, subnode);
    }

    function verifyENSOwnership(
        address ensAddress,
        address nameWrapperAddress,
        address claimant,
        string memory subdomain,
        bytes32 rootNode,
        bytes32 alphaRootNode
    ) external view returns (bool) {
        EnsLabelUtils.requireValidLabel(subdomain);
        return _verifyByRoot(ensAddress, nameWrapperAddress, claimant, subdomain, rootNode)
            || _verifyByRoot(ensAddress, nameWrapperAddress, claimant, subdomain, alphaRootNode);
    }

    function verifyMerkleOwnership(address claimant, bytes32[] calldata proof, bytes32 merkleRoot)
        external
        pure
        returns (bool)
    {
        return MerkleProof.verifyCalldata(proof, merkleRoot, keccak256(abi.encodePacked(claimant)));
    }

    /// @notice Stable ENS credential and its controller for per-job voting uniqueness.
    function validatorCredential(
        address ensAddress, address wrapper, address claimant, string memory label,
        bytes32 primaryRoot, bytes32 secondaryRoot
    ) external view returns (bytes32 node, address controller) {
        EnsLabelUtils.requireValidLabel(label);
        (node, controller) = _credential(ensAddress, wrapper, claimant, label, primaryRoot);
        if (node == bytes32(0)) return _credential(ensAddress, wrapper, claimant, label, secondaryRoot);
    }

    function _credential(
        address ensAddress, address wrapper, address claimant, string memory label, bytes32 root
    ) private view returns (bytes32 node, address controller) {
        if (root == bytes32(0)) return (bytes32(0), address(0));
        node = keccak256(abi.encodePacked(root, keccak256(bytes(label))));
        if (_verifyNameWrapperOwnership(ensAddress, wrapper, claimant, node)) {
            (, controller) = _staticcallAddress(wrapper, abi.encodeWithSelector(OWNER_OF_SELECTOR, uint256(node)));
        } else {
            controller = _resolverController(ensAddress, wrapper, node);
            if (controller == address(0) || !_resolverMatches(ensAddress, claimant, node)) {
                return (bytes32(0), address(0));
            }
        }
        if (controller == address(0)) return (bytes32(0), address(0));
    }

    function _verifyNameWrapperOwnership(
        address ensAddress,
        address nameWrapperAddress,
        address claimant,
        bytes32 subnode
    ) private view returns (bool) {
        if (nameWrapperAddress == address(0)) return false;
        // An unwrapped parent can revoke/reassign the registry node without clearing wrapper data.
        (bool registryOk, address registryOwner) = _staticcallAddress(ensAddress, abi.encodeWithSelector(OWNER_SELECTOR, subnode));
        if (!registryOk || registryOwner != nameWrapperAddress) return false;
        (bool ok, address owner) = _staticcallAddress(
            nameWrapperAddress,
            abi.encodeWithSelector(OWNER_OF_SELECTOR, uint256(subnode))
        );
        if (!ok || owner == address(0)) return false;
        if (owner == claimant) return true;

        address approved;
        (ok, approved) = _staticcallAddress(
            nameWrapperAddress,
            abi.encodeWithSelector(GET_APPROVED_SELECTOR, uint256(subnode))
        );
        if (ok && approved == claimant) return true;

        bool approvedForAll;
        (ok, approvedForAll) = _staticcallBool(
            nameWrapperAddress,
            abi.encodeWithSelector(IS_APPROVED_FOR_ALL_SELECTOR, owner, claimant)
        );
        return ok && approvedForAll;
    }

    function _verifyResolverOwnership(
        address ensAddress,
        address nameWrapperAddress,
        address claimant,
        bytes32 subnode
    ) private view returns (bool) {
        return _resolverController(ensAddress, nameWrapperAddress, subnode) != address(0)
            && _resolverMatches(ensAddress, claimant, subnode);
    }

    /// @dev ENS retains resolver records when a name is revoked or its wrapped owner expires.
    /// A stale address record is never a membership credential without a live controller.
    function _resolverController(address ensAddress, address wrapper, bytes32 node)
        private view returns (address controller)
    {
        (bool ok, address registryOwner) = _staticcallAddress(ensAddress, abi.encodeWithSelector(OWNER_SELECTOR, node));
        if (!ok || registryOwner == address(0)) return address(0);
        if (registryOwner != wrapper) return registryOwner;
        (ok, controller) = _staticcallAddress(wrapper, abi.encodeWithSelector(OWNER_OF_SELECTOR, uint256(node)));
        if (!ok) return address(0);
    }

    function _resolverMatches(address ensAddress, address claimant, bytes32 subnode) private view returns (bool) {
        if (ensAddress == address(0)) return false;
        (bool ok, address resolverAddress) = _staticcallAddress(
            ensAddress,
            abi.encodeWithSelector(RESOLVER_SELECTOR, subnode)
        );
        if (!ok || resolverAddress == address(0)) return false;
        address resolvedAddress;
        (ok, resolvedAddress) = _staticcallAddress(
            resolverAddress,
            abi.encodeWithSelector(ADDR_SELECTOR, subnode)
        );
        return ok && resolvedAddress == claimant;
    }

    function _staticcallAddress(address target, bytes memory payload) private view returns (bool ok, address result) {
        uint256 decoded;
        (ok, decoded) = _staticcallWord(target, payload);
        if (!ok || decoded > type(uint160).max) return (false, address(0));
        // The preceding bound rejects malformed ABI address words instead of truncating them.
        // forge-lint: disable-next-line(unsafe-typecast)
        result = address(uint160(decoded));
    }

    function _staticcallBool(address target, bytes memory payload) private view returns (bool ok, bool result) {
        uint256 decoded;
        (ok, decoded) = _staticcallWord(target, payload);
        if (!ok) return (false, false);
        if (decoded > 1) return (false, false);
        result = decoded == 1;
    }

    function _staticcallWord(address target, bytes memory payload) private view returns (bool ok, uint256 word) {
        assembly {
            ok := staticcall(ENS_STATICCALL_GAS_LIMIT, target, add(payload, 0x20), mload(payload), 0x00, 0x20)
            if lt(returndatasize(), 0x20) {
                ok := 0
            }
            if ok {
                returndatacopy(0x00, 0x00, 0x20)
                word := mload(0x00)
            }
        }
    }
}
