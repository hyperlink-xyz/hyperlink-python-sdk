import eth_account
from eth_account.messages import encode_typed_data

from hyperliquid.exchange import Exchange
from hyperliquid.utils.constants import MAINNET_API_URL, TESTNET_API_URL
from hyperliquid.utils.signing import (
    HYPERLINK_SIGN_DOMAIN,
    HYPERLIQUID_SIGN_DOMAIN,
    sign_inner,
    user_signed_payload,
)

# Private key 1, the key behind tee's test_user_signed_domain_selects_signing_domain vectors.
TEE_WALLET = eth_account.Account.from_key("0x" + "00" * 31 + "01")
BUILDER = "0x0000000000000000000000000000000000000001"
APPROVE_AGENT_TYPES = [
    {"name": "hyperliquidChain", "type": "string"},
    {"name": "agentAddress", "type": "address"},
    {"name": "agentName", "type": "string"},
    {"name": "nonce", "type": "uint64"},
]
APPROVE_BUILDER_FEE_TYPES = [
    {"name": "hyperliquidChain", "type": "string"},
    {"name": "maxFeeRate", "type": "string"},
    {"name": "builder", "type": "address"},
    {"name": "nonce", "type": "uint64"},
]


def _signature_hex(signature):
    return signature["r"] + signature["s"][2:] + format(signature["v"], "02x")


def _exchange(base_url, monkeypatch):
    exchange = Exchange(
        TEE_WALLET,
        base_url,
        meta={"universe": [{"name": "BTC", "szDecimals": 5}]},
        spot_meta={"universe": [], "tokens": []},
        perp_dexs=[""],
    )
    posted = []
    monkeypatch.setattr(exchange, "post", lambda _path, payload: posted.append(payload))
    return exchange, posted


def test_domains_match_tee_vectors():
    action = {
        "hyperliquidChain": "Mainnet",
        "agentAddress": "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "agentName": "",
        "nonce": 1234567890,
        "signatureChainId": "0xa4b1",
    }
    expected = {
        HYPERLIQUID_SIGN_DOMAIN: "0x43d88721fe8d464f05e8ddb618562fc86e049c316093060131b7daa077fb7455611fa4b138300892dfff73cc7f69501caa7df2787c4202edd538702f467c1e1d1c",
        HYPERLINK_SIGN_DOMAIN: "0x9ea39e16f51cc15d57e71a3d174e59ba793dab07c83a4109485676356c147505503934a6e14f959dc423bd26a0ed50ad5c4711d52d3d93a0c4ee6e572952a9cf1b",
    }
    for domain, signature in expected.items():
        data = user_signed_payload("HyperliquidTransaction:ApproveAgent", APPROVE_AGENT_TYPES, action, domain)
        assert _signature_hex(sign_inner(TEE_WALLET, data)) == signature


def test_hyperlink_url_signs_user_actions_in_hyperlink_domain(monkeypatch):
    exchange, posted = _exchange(MAINNET_API_URL, monkeypatch)
    exchange.approve_builder_fee(BUILDER, "0.001%")
    exchange.order("BTC", True, 0.001, 50000, {"limit": {"tif": "Gtc"}})

    payload = posted[0]
    assert payload["signatureDomain"] == HYPERLINK_SIGN_DOMAIN
    data = user_signed_payload(
        "HyperliquidTransaction:ApproveBuilderFee", APPROVE_BUILDER_FEE_TYPES, payload["action"], HYPERLINK_SIGN_DOMAIN
    )
    signature = payload["signature"]
    recovered = eth_account.Account.recover_message(
        encode_typed_data(full_message=data), vrs=(signature["v"], signature["r"], signature["s"])
    )
    assert recovered == TEE_WALLET.address
    assert "signatureDomain" not in posted[1]


def test_hyperliquid_url_keeps_hyperliquid_domain(monkeypatch):
    exchange, posted = _exchange(TESTNET_API_URL, monkeypatch)
    exchange.approve_builder_fee(BUILDER, "0.001%")
    assert exchange.user_signed_domain == HYPERLIQUID_SIGN_DOMAIN
    assert "signatureDomain" not in posted[0]
