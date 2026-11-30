from django.urls import path
from . import views

app_name = 'zones'

urlpatterns = [
    path('api/safety-features/', views.api_safety_features, name='api_safety_features'),
    path('api/facilities/', views.api_facilities, name='api_facilities'),
    path('api/map-roads/', views.api_map_roads, name='api_map_roads'),
    path('api/map-tiles/makkah.pmtiles', views.api_makkah_pmtiles, name='api_makkah_pmtiles'),
    path('api/map-data/', views.api_map_data, name='api_map_data'),
    path('api/visitor-places/', views.api_visitor_places, name='api_visitor_places'),
    path('api/status/', views.api_zones_status, name='api_status'),
    path('map/', views.live_map_view, name='live_map'),
    path('live-map/', views.live_map_view, name='live_map_alias'),
    path('discover/', views.discover_makkah_view, name='discover_makkah'),
    path('api/ping/', views.api_location_ping, name='api_ping'),
    path('api/telemetry/ping/', views.api_location_ping, name='api_telemetry_ping'),
]
