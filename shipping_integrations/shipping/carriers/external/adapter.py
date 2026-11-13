"""The External carrier: labels made elsewhere (e.g. a marketplace label), registered with
`labels.register_external_label`. It never creates a label itself."""

from ...core.adapter import BaseAdapter, Capabilities
from ...core.address import SUPPORTED_COUNTRIES
from ...core.enums import Direction, LabelFormat, ServiceLevel


class ExternalAdapter(BaseAdapter):
	code = "external"
	title = "External"
	capabilities = Capabilities(
		directions=frozenset({Direction.OUTBOUND, Direction.RETURN}),
		multi_parcel=True,
		void=False,
		reserve_tracking_numbers=False,
		find_by_reference=False,
		tracking_pull=False,
		tracking_push=False,
		return_in_box=False,
		label_formats=frozenset({LabelFormat.PDF_A6_PORTRAIT}),
		required_credentials=frozenset(),
	)

	def available_services(self, account, *, origin, destination, direction):
		"""Whatever the other party offers; we only limit the route to the supported countries."""
		if origin not in SUPPORTED_COUNTRIES or destination not in SUPPORTED_COUNTRIES:
			return frozenset()
		return frozenset(ServiceLevel)
