"""The back office of a store."""

from django.urls import path

from billing import views as billing
from products.views import inventory

from .views import setup, staff

urlpatterns = [
    path("enter/", staff.enter, name="enter"),
    path("join/<str:token>/", staff.join, name="join"),
    path("staff/", staff.home, name="staff_home"),
    path("staff/settings/", staff.store_settings, name="store_settings"),
    path("staff/team/", staff.team, name="team"),
    path("staff/team/<int:id>/remove/", staff.team_remove, name="team_remove"),
    path("staff/invitations/<int:id>/remove/", staff.invitation_remove, name="invitation_remove"),
    path("staff/domain/", staff.domain, name="domain"),
    path("staff/domain/<int:id>/verify/", staff.domain_verify, name="domain_verify"),
    path("staff/domain/<int:id>/remove/", staff.domain_remove, name="domain_remove"),
    path("staff/billing/", billing.billing, name="billing"),
    path("staff/billing/pay/", billing.pay, name="pay"),
    path("staff/billing/esewa/<uuid:reference>/", billing.esewa_return, name="esewa_return"),
    path("staff/billing/khalti/", billing.khalti_return, name="khalti_return"),
    path("staff/products/import/", inventory.import_file, name="import_products"),
    path("staff/products/export/", inventory.export_file, name="export_products"),
    path("staff/setup/<slug:kind>/", setup.setup_list, name="setup_list"),
    path("staff/setup/<slug:kind>/add/", setup.setup_edit, name="setup_add"),
    path("staff/setup/<slug:kind>/<int:id>/", setup.setup_edit, name="setup_edit"),
    path("staff/setup/<slug:kind>/<int:id>/delete/", setup.setup_delete, name="setup_delete"),
]
