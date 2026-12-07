import json

import eth_account
from eth_account.messages import encode_typed_data

from hyperliquid.exchange import Exchange
from hyperliquid.utils.constants import MAINNET_API_URL
from hyperliquid.utils.signing import (
    WITHDRAW_ACTION_SIGN_TYPES,
    action_hash,
    construct_phantom_agent,
    l1_payload,
    user_signed_payload,
)
from hyperliquid.utils.types import UserFillsSubscription
from hyperliquid.websocket_manager import WebsocketManager

WALLET = eth_account.Account.from_key("0x0123456789012345678901234567890123456789012345678901234567890123")
VAULT = "0x1719884eb866cb12b2287399b15f7db5e7d775ea"


def _exchange(monkeypatch, vault_address=None):
    exchange = Exchange(
        WALLET,
        MAINNET_API_URL,
        meta={"universe": [{"name": "BTC", "szDecimals": 5}]},
        vault_address=vault_address,
        spot_meta={"universe": [], "tokens": []},
        perp_dexs=[""],
    )
    posted = []
    monkeypatch.setattr(exchange, "post", lambda _path, payload: posted.append(payload))
    return exchange, posted


def _recover(typed_data, signature):
    return eth_account.Account.recover_message(
        encode_typed_data(full_message=typed_data), vrs=(signature["v"], signature["r"], signature["s"])
    )


def test_withdraw_signs_with_mainnet_withdraw_chain_id(monkeypatch):
    exchange, posted = _exchange(monkeypatch)
    exchange.withdraw("USDC", 1.5, "0x0000000000000000000000000000000000000001")
    payload = posted[0]
    sign_action = {
        "destination": "0x0000000000000000000000000000000000000001",
        "token": "USDC",
        "amount": "1.5",
        "nonce": payload["nonce"],
        "signatureChainId": "0xa4b1",
        "hyperliquidChain": "Mainnet",
    }
    typed_data = user_signed_payload("HyperliquidTransaction:Withdraw", WITHDRAW_ACTION_SIGN_TYPES, sign_action)
    assert typed_data["domain"]["chainId"] == 42161
    assert _recover(typed_data, payload["signature"]) == WALLET.address


def test_signed_read_binds_vault_address(monkeypatch):
    exchange, posted = _exchange(monkeypatch, VAULT)
    exchange.clearinghouse_state()
    payload = posted[0]
    assert payload["vaultAddress"] == VAULT
    phantom_agent = construct_phantom_agent(action_hash(payload["action"], VAULT, payload["nonce"], None), True)
    assert _recover(l1_payload(phantom_agent), payload["signature"]) == WALLET.address


def test_orders_and_modifies_get_a_cloid(monkeypatch):
    exchange, posted = _exchange(monkeypatch)
    exchange.order("BTC", True, 0.001, 50000, {"limit": {"tif": "Gtc"}})
    exchange.modify_order(1, "BTC", True, 0.001, 50000, {"limit": {"tif": "Gtc"}})
    order_cloid = posted[0]["action"]["orders"][0]["c"]
    modify_cloid = posted[1]["action"]["modifies"][0]["order"]["c"]
    assert len(order_cloid) == 34 and len(modify_cloid) == 34
    assert order_cloid != modify_cloid


def test_reconnect_resends_active_subscriptions(monkeypatch):
    manager = WebsocketManager(MAINNET_API_URL, wallet=WALLET, is_mainnet=True)
    sent = []
    monkeypatch.setattr(manager.ws, "send", lambda message: sent.append(json.loads(message)))
    manager.on_open(manager.ws)
    subscription: UserFillsSubscription = {"type": "userFills", "user": WALLET.address}
    manager.subscribe(subscription, lambda _msg: None)

    manager.on_open(manager.ws)

    assert [message["subscription"] for message in sent] == [subscription, subscription]
    assert all("signature" in message for message in sent)
    assert len(manager.active_subscriptions["userFills:" + WALLET.address.lower()]) == 1
