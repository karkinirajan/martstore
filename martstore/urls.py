from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "MartStore admin"
admin.site.site_title = "MartStore"
admin.site.index_title = "Store setup"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("products.urls")),
    path("", include("orders.urls")),
    path("users/", include("users.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
