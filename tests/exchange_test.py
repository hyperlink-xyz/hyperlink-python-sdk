import eth_account
import pytest

from hyperliquid.exchange import Exchange
from hyperliquid.utils.constants import TESTNET_API_URL
from hyperliquid.utils.signing import recover_agent_or_user_from_l1_action
from hyperliquid.websocket_manager import WebsocketManager

WALLET = eth_account.Account.from_key("0x0123456789012345678901234567890123456789012345678901234567890123")
VAULT = "0x1719884eb866cb12b2287399b15f7db5e7d775ea"
DESTINATION = "0x5e9ee1089755c3435139848e47e6635505d5a13a"
NOISY_AMOUNT = 0.1 + 0.2


def make_exchange(monkeypatch, vault_address=None):
    exchange = Exchange(
        WALLET,
        TESTNET_API_URL,
        meta={"universe": []},
        spot_meta={"universe": [], "tokens": []},
        vault_address=vault_address,
    )
    posted = []
    monkeypatch.setattr(exchange, "post", lambda _path, payload: posted.append(payload))
    return exchange, posted


AMOUNT_CALLS = {
    "usd_class_transfer": lambda ex: ex.usd_class_transfer(NOISY_AMOUNT, True),
    "send_asset": lambda ex: ex.send_asset(DESTINATION, "", "spot", "USDC", NOISY_AMOUNT),
    "sub_account_spot_transfer": lambda ex: ex.sub_account_spot_transfer(DESTINATION, True, "USDC", NOISY_AMOUNT),
    "usd_transfer": lambda ex: ex.usd_transfer(NOISY_AMOUNT, DESTINATION),
    "spot_transfer": lambda ex: ex.spot_transfer(NOISY_AMOUNT, DESTINATION, "USDC"),
    "withdraw_from_bridge": lambda ex: ex.withdraw_from_bridge(NOISY_AMOUNT, DESTINATION),
    "withdraw": lambda ex: ex.withdraw("USDC", NOISY_AMOUNT, DESTINATION),
}


@pytest.mark.parametrize("call", AMOUNT_CALLS.values(), ids=AMOUNT_CALLS.keys())
def test_amounts_have_no_float_noise(monkeypatch, call):
    exchange, posted = make_exchange(monkeypatch)
    call(exchange)
    assert posted[0]["action"]["amount"] == "0.3"


USER_SIGNED_CALLS = {
    "usd_class_transfer": lambda ex: ex.usd_class_transfer(1, True),
    "send_asset": lambda ex: ex.send_asset(DESTINATION, "", "spot", "USDC", 1),
    "usd_transfer": lambda ex: ex.usd_transfer(1, DESTINATION),
    "spot_transfer": lambda ex: ex.spot_transfer(1, DESTINATION, "USDC"),
    "withdraw_from_bridge": lambda ex: ex.withdraw_from_bridge(1, DESTINATION),
    "token_delegate": lambda ex: ex.token_delegate(DESTINATION, 1, False),
    "approve_agent": lambda ex: ex.approve_agent("bot"),
    "approve_builder_fee": lambda ex: ex.approve_builder_fee(DESTINATION, "0.001%"),
}


@pytest.mark.parametrize("call", USER_SIGNED_CALLS.values(), ids=USER_SIGNED_CALLS.keys())
def test_user_signed_actions_omit_vault(monkeypatch, call):
    exchange, posted = make_exchange(monkeypatch, VAULT)
    call(exchange)
    assert posted[0]["vaultAddress"] is None


L1_CALLS = {
    "set_referrer": lambda ex: ex.set_referrer("CODE"),
    "create_sub_account": lambda ex: ex.create_sub_account("sub"),
    "sub_account_transfer": lambda ex: ex.sub_account_transfer(DESTINATION, True, 1),
    "sub_account_spot_transfer": lambda ex: ex.sub_account_spot_transfer(DESTINATION, True, "USDC", 1),
    "vault_usd_transfer": lambda ex: ex.vault_usd_transfer(DESTINATION, True, 1),
    "use_big_blocks": lambda ex: ex.use_big_blocks(True),
    "schedule_cancel": lambda ex: ex.schedule_cancel(None),
    "noop": lambda ex: ex.noop(1),
}


@pytest.mark.parametrize("call", L1_CALLS.values(), ids=L1_CALLS.keys())
def test_l1_envelope_vault_matches_signature(monkeypatch, call):
    exchange, posted = make_exchange(monkeypatch, VAULT)
    call(exchange)
    payload = posted[0]
    signer = recover_agent_or_user_from_l1_action(
        payload["action"], payload["signature"], payload["vaultAddress"], payload["nonce"], None, False
    )
    assert signer == WALLET.address


def test_vault_actions_keep_vault(monkeypatch):
    exchange, posted = make_exchange(monkeypatch, VAULT)
    exchange.schedule_cancel(None)
    assert posted[0]["vaultAddress"] == VAULT


def test_testnet_urls_point_at_hyperlink():
    assert TESTNET_API_URL == "https://api.hyperlink-testnet.xyz"
    assert WebsocketManager(TESTNET_API_URL).ws.url == "wss://api.hyperlink-testnet.xyz/ws"
