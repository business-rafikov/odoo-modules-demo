"""Client for the payout part of the NOWPayments API, and a simulation of it. No database access.

Written from the public API reference, https://documenter.getpostman.com/view/7907941/2s93JusNJt.
"""
import json
import logging
import re
from decimal import Decimal, InvalidOperation

import requests

_logger = logging.getLogger(__name__)

API_URL = 'https://api.nowpayments.io/v1'
TIMEOUT = 40
DECIMALS = Decimal('0.000001')
MAX_LOOKUP_PAGES = 5
LOOKUP_PAGE_SIZE = 50
SIMULATED_ID = 'SIM-'


class PayoutError(Exception):
    """Base class. The message can be shown to the user."""


class PayoutRefusedError(PayoutError):
    """NOWPayments certainly did not accept the request."""


class PayoutUncertainError(PayoutError):
    """It is unknown whether NOWPayments received and accepted the request."""


def to_amount(value):
    """Return a coin amount with the 6 decimals that payouts can have."""
    try:
        return Decimal(str(value)).quantize(DECIMALS)
    except InvalidOperation as error:
        raise PayoutUncertainError("NOWPayments gave an unreadable amount.") from error


class NowPaymentsClient:

    simulated = False

    def __init__(self, api_key, email, password):
        if not (api_key and email and password):
            raise PayoutRefusedError("The API key, email or password of NOWPayments is missing in the settings.")
        self._api_key = api_key
        self._email = email
        self._password = password
        self._token = None

    def _clean(self, text):
        """Remove secrets from a text that will be shown or stored."""
        text = str(text)
        for secret in (self._password, self._api_key, self._token, self._email):
            if secret:
                text = text.replace(secret, '***')
        return re.sub(r'\s+', ' ', text)[:300]

    def _request(self, method, path, body=None, params=None, token=False, secret=False):
        """Send one request. It is never repeated automatically.

        :param bool token: whether the login token is needed
        :param bool secret: whether the answer must not appear in a message
        """
        headers = {'x-api-key': self._api_key}
        if token:
            headers['Authorization'] = f'Bearer {self._login()}'
        try:
            response = requests.request(
                method, API_URL + path, json=body, params=params, headers=headers, timeout=TIMEOUT,
                # A payout must never go to another server.
                allow_redirects=False,
            )
        except requests.ConnectTimeout as error:
            raise PayoutRefusedError("NOWPayments cannot be reached.") from error
        except requests.RequestException as error:
            _logger.info("NOWPayments request %s failed: %s", path, type(error).__name__)
            raise PayoutUncertainError("The connection to NOWPayments was interrupted.") from error
        if 400 <= response.status_code < 500 and response.status_code != 408:
            raise PayoutRefusedError(f"NOWPayments refused: {self._get_message(response)}")
        if response.status_code not in (200, 201):
            raise PayoutUncertainError(f"NOWPayments answered with an error (HTTP {response.status_code}).")
        text = response.text.strip()
        if text in ('', 'OK'):
            return {}
        try:
            # Amounts must not pass through binary numbers.
            result = json.loads(text, parse_float=Decimal)
        except ValueError as error:
            raise PayoutUncertainError("NOWPayments gave an unreadable answer.") from error
        if not isinstance(result, dict):
            raise PayoutUncertainError("NOWPayments gave an unexpected answer.")
        return result

    def _get_message(self, response):
        try:
            message = response.json().get('message')
        except (ValueError, AttributeError):
            message = None
        return self._clean(message or f'HTTP {response.status_code}')

    def _login(self):
        """Get a token. It is valid for 5 minutes and is kept only as long as this object."""
        if not self._token:
            try:
                self._token = self._request('POST', '/auth', {'email': self._email, 'password': self._password})['token']
            except (KeyError, PayoutUncertainError) as error:
                # No payout was requested yet, so this is certain.
                raise PayoutRefusedError("The login at NOWPayments failed.") from error
        return self._token

    def get_estimate(self, amount, currency, code):
        result = self._request('GET', '/estimate', params={
            'amount': format(Decimal(str(amount)), 'f'), 'currency_from': currency.lower(), 'currency_to': code,
        })
        return to_amount(result.get('estimated_amount'))

    def get_fee(self, amount, code):
        result = self._request('GET', '/payout/fee', params={'currency': code, 'amount': format(amount, 'f')})
        return to_amount(result.get('fee') or 0)

    def check_payout(self, address, memo, code, amount, fee):
        """Ask everything that can be known before a payout is requested.

        :raise PayoutError: if the payout would fail
        """
        self._request('POST', '/payout/validate-address', {
            'address': address, 'currency': code, 'extra_id': memo or None,
        })
        minimum = to_amount(self._request('GET', f'/payout-withdrawal/min-amount/{code}').get('result') or 0)
        if amount < minimum:
            raise PayoutRefusedError(f"The smallest possible payout is {minimum} {code.upper()}.")
        balance = self._request('GET', '/balance').get(code)
        available = to_amount((balance or {}).get('amount') or 0)
        if available < amount + fee:
            raise PayoutRefusedError(
                f"The balance at NOWPayments is {available} {code.upper()}, but {amount} plus a fee of about {fee} is needed.",
            )

    def test_connection(self):
        """Log in and read the balance. Sends no money.

        :return: dict of coin code -> available amount
        """
        self._login()
        return {
            code: to_amount(balance.get('amount') or 0)
            for code, balance in self._request('GET', '/balance').items() if isinstance(balance, dict)
        }

    def create_payout(self, address, memo, code, amount, external_id, description):
        """Request a payout. Nothing is sent before it is confirmed with the code of the second factor."""
        withdrawal = {
            'address': address, 'currency': code, 'amount': float(amount),
            'unique_external_id': external_id, 'payout_description': description,
        }
        if memo:
            withdrawal['extra_id'] = memo
        return self._request('POST', '/payout', {'withdrawals': [withdrawal]}, token=True)

    def confirm_payout(self, batch_id, code):
        self._request('POST', f'/payout/{batch_id}/verify', {'verification_code': code}, token=True)

    def get_payout(self, batch_id):
        return self._request('GET', f'/payout/{batch_id}')

    def find_payout(self, external_id, since):
        """Return the withdrawal with our identifier, or None.

        :param date since: first day on which it can have been created
        """
        for page in range(MAX_LOOKUP_PAGES):
            payouts = self._request('GET', '/payout', params={
                'date_from': since.isoformat(), 'order_by': 'dateCreated', 'order': 'desc',
                'limit': LOOKUP_PAGE_SIZE, 'page': page,
            }).get('payouts')
            if not isinstance(payouts, list):
                raise PayoutUncertainError("NOWPayments gave an unexpected answer.")
            for withdrawal in payouts:
                if withdrawal.get('unique_external_id') == external_id:
                    return withdrawal
            if len(payouts) < LOOKUP_PAGE_SIZE:
                return None
        raise PayoutUncertainError("There are too many payouts to search all of them.")


class SimulatedClient:
    """Behaves like NOWPayments with enough money, but sends nothing and uses no network."""

    simulated = True

    def __init__(self, payout=None):
        """
        :param dict payout: the withdrawal as it was requested, for questions about its state
        """
        self._payout = payout or {}

    def get_estimate(self, amount, currency, code):
        # The caller passes the value in US dollars.
        return to_amount(amount)

    def get_fee(self, amount, code):
        return to_amount(1)

    def check_payout(self, address, memo, code, amount, fee):
        pass

    def create_payout(self, address, memo, code, amount, external_id, description):
        batch_id = SIMULATED_ID + external_id[:8]
        return {'id': batch_id, 'withdrawals': [{
            'id': f'{batch_id}-1', 'address': address, 'currency': code, 'amount': str(amount),
            'extra_id': memo or None, 'unique_external_id': external_id, 'status': 'CREATING',
        }]}

    def confirm_payout(self, batch_id, code):
        pass

    def get_payout(self, batch_id):
        return {'id': batch_id, 'withdrawals': [{**self._payout, 'hash': 'simulated', 'fee': '1'}]}

    def find_payout(self, external_id, since):
        return None
