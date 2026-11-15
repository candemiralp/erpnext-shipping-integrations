app_name = "shipping_integrations"
app_title = "Shipping Integrations"
app_publisher = "Magnatlas"
app_description = "Integrates with major EU carriers"
app_email = "opensource@candemiralp.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "shipping_integrations",
# 		"logo": "/assets/shipping_integrations/logo.png",
# 		"title": "Shipping Integrations",
# 		"route": "/shipping_integrations",
# 		"has_permission": "shipping_integrations.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/shipping_integrations/css/shipping_integrations.css"
# app_include_js = "/assets/shipping_integrations/js/shipping_integrations.js"
# The label flow's shared dialogs (story 06a), used by forms and the shipping desk report. A bundle,
# so `bench build` gives it a content-hashed URL and browsers never keep a stale copy.
app_include_js = ["shipping_ui.bundle.js"]

# include js, css files in header of web template
# web_include_css = "/assets/shipping_integrations/css/shipping_integrations.css"
# web_include_js = "/assets/shipping_integrations/js/shipping_integrations.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "shipping_integrations/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Shipment": "public/js/shipment.js",
	"Address": "public/js/address.js",
	"Delivery Note": "public/js/delivery_note.js",
}
doctype_list_js = {"Shipment": "public/js/shipment_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "shipping_integrations/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "shipping_integrations.utils.jinja_methods",
# 	"filters": "shipping_integrations.utils.jinja_filters"
# }

# Installation
# ------------

before_install = "shipping_integrations.install.before_install"
after_install = "shipping_integrations.install.after_install"
after_migrate = "shipping_integrations.install.after_migrate"

# Shipping extension points
# -------------------------
# Code to run is resolved only from these hooks, never from strings stored in the
# database.
#
# shipping_carriers = {"<code>": "dotted.path.to.AdapterClass"}
# The class subclasses shipping.core.adapter.BaseAdapter and its `code` equals the key.
# A code may be registered by one app only; a broken registration fails loudly.
shipping_carriers = {
	"external": "shipping_integrations.shipping.carriers.external.adapter.ExternalAdapter",
	"postnl": "shipping_integrations.shipping.carriers.postnl.adapter.PostNLAdapter",
}
#
# shipping_event_handlers = {"<event type>" or "*": ["dotted.path.to.handler", ...]}
# A handler receives one argument, the event dict (schema 1, see the README). This app registers one
# itself: on-request return labels are emailed to the customer (story 13).
shipping_event_handlers = {
	"return_label_created": [
		"shipping_integrations.shipping.services.return_delivery.on_return_label_created",
	],
}

# Uninstallation
# ------------

# before_uninstall = "shipping_integrations.uninstall.before_uninstall"
# after_uninstall = "shipping_integrations.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "shipping_integrations.utils.before_app_install"
# after_app_install = "shipping_integrations.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "shipping_integrations.utils.before_app_uninstall"
# after_app_uninstall = "shipping_integrations.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "shipping_integrations.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "shipping_integrations.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "shipping_integrations.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["shipping_integrations.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Shipment": {
		"validate": "shipping_integrations.shipping.services.shipments.validate",
		"before_submit": "shipping_integrations.shipping.services.shipments.before_submit",
		"before_cancel": "shipping_integrations.shipping.services.voiding.before_cancel",
	},
	"Address": {
		"validate": "shipping_integrations.shipping.services.addresses.validate",
	},
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	"cron": {
		"*/10 * * * *": ["shipping_integrations.shipping.services.labels.sweep"],
		"*/15 * * * *": ["shipping_integrations.shipping.services.tracking.poll"],
		"*/5 * * * *": ["shipping_integrations.shipping.services.events.sweep"],
	},
	"daily": [
		"shipping_integrations.shipping.services.log.delete_old_logs",
		"shipping_integrations.shipping.services.events.delete_old_events",
	],
}

# scheduler_events = {
# 	"all": [
# 		"shipping_integrations.tasks.all"
# 	],
# 	"daily": [
# 		"shipping_integrations.tasks.daily"
# 	],
# 	"hourly": [
# 		"shipping_integrations.tasks.hourly"
# 	],
# 	"weekly": [
# 		"shipping_integrations.tasks.weekly"
# 	],
# 	"monthly": [
# 		"shipping_integrations.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "shipping_integrations.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "shipping_integrations.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "shipping_integrations.task.get_dashboard_data"
# }
override_doctype_dashboards = {
	"Shipment": "shipping_integrations.shipping.services.shipments.dashboard",
}

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]
# A log row or outbox event records what happened; it never blocks deleting the document it refers
# to (ADR-011, ADR-016).
ignore_links_on_delete = ["Shipping Log", "Shipping Event"]

# Request Events
# ----------------
# before_request = ["shipping_integrations.utils.before_request"]
# after_request = ["shipping_integrations.utils.after_request"]

# Job Events
# ----------
# before_job = ["shipping_integrations.utils.before_job"]
# after_job = ["shipping_integrations.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"shipping_integrations.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []
