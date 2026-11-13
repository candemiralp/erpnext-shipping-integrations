"""PostNL v4 authenticates every call with the account's API key in the `apikey` header. There is no
OAuth for v4 (ADR-008)."""

from ...core.errors import CarrierAuthError
from ...core.model import AccountConfig
from ...http.auth import ApiKeyHeader

HEADER = "apikey"


def make_auth(account: AccountConfig) -> ApiKeyHeader:
	key = account.credentials.get("api_key")
	if not key:
		raise CarrierAuthError(
			f"Carrier Account {account.name} has no PostNL API key", details={"account": account.name}
		)
	return ApiKeyHeader(HEADER, key)
