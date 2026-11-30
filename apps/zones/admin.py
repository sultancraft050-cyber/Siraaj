from django.contrib import admin
from zones.models import Zone, LocationPing, SafetyMapFeature, VisitorPlace, MapRoad


@admin.register(VisitorPlace)
class VisitorPlaceAdmin(admin.ModelAdmin):
    list_display = ('name_en', 'public_category', 'area', 'accuracy_level', 'verification_date', 'enabled')
    list_filter = ('category', 'public_category', 'accuracy_level', 'enabled', 'verification_date')
    search_fields = ('name_en', 'name_ar', 'area', 'address', 'source', 'official_website')


@admin.register(SafetyMapFeature)
class SafetyMapFeatureAdmin(admin.ModelAdmin):
    list_display = ('name', 'public_category', 'category', 'accuracy_level', 'verified_at', 'enabled')
    list_filter = ('category', 'public_category', 'accuracy_level', 'enabled', 'verified_at')
    search_fields = ('name', 'name_ar', 'name_en', 'source', 'source_url')


@admin.register(MapRoad)
class MapRoadAdmin(admin.ModelAdmin):
    list_display = ('road_id', 'name_en', 'road_type', 'access_type', 'area', 'priority', 'verification_date', 'enabled')
    list_filter = ('road_type', 'access_type', 'priority', 'enabled', 'verification_date')
    search_fields = ('road_id', 'name_ar', 'name_en', 'area', 'source')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ('code', 'name_en', 'site_type', 'floor_level', 'safe_capacity', 'center_lat', 'center_lng')
    list_filter = ('site_type', 'floor_level')
    search_fields = ('code', 'name_en', 'name_ar')


@admin.register(LocationPing)
class LocationPingAdmin(admin.ModelAdmin):
    list_display = ('pilgrim', 'zone', 'lat', 'lng', 'accuracy_meters', 'timestamp')
    list_filter = ('zone', 'timestamp')
