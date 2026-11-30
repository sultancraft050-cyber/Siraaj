import json
import math
from datetime import datetime, timezone as dt_timezone
from django.shortcuts import render
from django.conf import settings
from django.http import JsonResponse, StreamingHttpResponse, FileResponse, Http404
from django.views.decorators.http import require_GET
from django.utils import timezone
from .models import Zone, LocationPing, SafetyMapFeature, VisitorPlace, MapRoad, MAP_LAT_MIN, MAP_LAT_MAX, MAP_LNG_MIN, MAP_LNG_MAX
from .utils import determine_zone_for_point, haversine_distance

MIN_PING_INTERVAL_SECONDS = 3.0


def landing_home(request):
    places_count = VisitorPlace.objects.filter(enabled=True).count()
    facilities_count = SafetyMapFeature.objects.filter(enabled=True, verified_at__isnull=False).count()
    return render(request, 'home.html', {
        'places_count': places_count,
        'facilities_count': facilities_count,
    })


def discover_makkah_view(request):
    places = []
    for place in VisitorPlace.objects.filter(enabled=True).order_by('category', 'name_en'):
        try:
            place.full_clean()
        except Exception:
            continue
        places.append(place)
    query = request.GET.get('q', '').strip().casefold()
    category = request.GET.get('category', '').upper()
    places = [
        p for p in places
        if (not category or p.category == category)
        and (not query or query in (p.name_en + p.name_ar + p.description + p.area).casefold())
    ]
    categories = [{'code': code, 'label': label} for code, label in VisitorPlace.CATEGORY_CHOICES]
    return render(request, 'zones/discover_makkah.html', {'places': places, 'categories': categories})


@require_GET
def api_visitor_places(request):
    from django.db.models import Q
    rows = VisitorPlace.objects.filter(enabled=True)
    category = request.GET.get('category', '').strip().upper()
    area = request.GET.get('area', '').strip()
    accessible = request.GET.get('accessible') == '1'
    query = request.GET.get('q', '').strip()
    if category:
        rows = rows.filter(public_category=category) if category in dict(VisitorPlace.PUBLIC_CATEGORY_CHOICES) else rows.filter(category=category)
    if area:
        rows = rows.filter(area__icontains=area)
    if query:
        rows = rows.filter(
            Q(name_en__icontains=query) | Q(name_ar__icontains=query)
            | Q(description__icontains=query) | Q(area__icontains=query)
        )
    data = []
    for place in rows:
        try:
            place.full_clean()
        except Exception:
            continue
        has_accessibility = isinstance(place.accessibility, dict) and any(bool(v) for v in place.accessibility.values())
        if accessible and not has_accessibility:
            continue
        data.append({
            'id': place.id,
            'source_type': 'visitor_place',
            'name_ar': place.name_ar,
            'name_en': place.name_en,
            'translations': place.translations,
            'category': place.category,
            'public_category': place.public_category,
            'description': place.description,
            'description_ar': place.description_ar,
            'description_en': place.description_en,
            'area': place.area,
            'coordinates': place.coordinates,
            'address': place.address,
            'accessibility': place.accessibility,
            'facilities': place.facilities,
            'official_website': place.official_website,
            'booking_url': place.booking_url,
            'phone': place.phone,
            'opening_hours': place.opening_hours,
            'source': place.source,
            'source_url': place.source_url,
            'verification_date': place.verification_date.isoformat() if place.verification_date else None,
            'stale': place.is_stale,
            'freshness': 'stale' if place.is_stale else 'current',
            'accuracy_level': place.accuracy_level,
            'enabled': place.enabled,
            'provenance': 'admin_curated',
        })
    return JsonResponse({'places': data, 'note': 'Planning information. Verify current availability before visiting.'})


def live_map_view(request):
    zones = Zone.objects.all().order_by('site_type', 'floor_level')
    return render(request, 'zones/live_map.html', {
        'zones': zones,
        'map_provider': getattr(settings, 'SIRAAJ_MAP_PROVIDER', 'openfreemap'),
        'map_style_url': getattr(settings, 'SIRAAJ_MAP_STYLE_URL', ''),
        'map_attribution': getattr(settings, 'SIRAAJ_MAP_ATTRIBUTION', '© OpenStreetMap contributors'),
        'map_version': getattr(settings, 'SIRAAJ_MAP_VERSION', ''),
    })


@require_GET
def api_makkah_pmtiles(request):
    archive = settings.BASE_DIR / 'static' / 'maps' / 'makkah' / 'makkah.pmtiles'
    if not archive.exists():
        raise Http404('PMTiles archive is not available')
    size = archive.stat().st_size
    response_headers = {
        'Accept-Ranges': 'bytes',
        'Cache-Control': 'public, max-age=86400',
        'Content-Disposition': 'inline; filename="makkah.pmtiles"',
    }
    range_header = request.headers.get('Range', '')
    if not range_header.startswith('bytes='):
        response = FileResponse(open(archive, 'rb'), content_type='application/octet-stream')
        response['Content-Length'] = str(size)
        for key, value in response_headers.items():
            response[key] = value
        return response
    try:
        raw_range = range_header[6:].split(',', 1)[0].strip()
        start_text, end_text = (raw_range.split('-', 1) + [''])[:2]
        if start_text:
            start = int(start_text)
            end = int(end_text) if end_text else size - 1
        else:
            suffix = int(end_text)
            if suffix <= 0:
                raise ValueError
            start = max(0, size - suffix)
            end = size - 1
        if start < 0 or start >= size or end < start:
            raise ValueError
        end = min(end, size - 1)
    except (TypeError, ValueError):
        response = StreamingHttpResponse(status=416, content_type='application/octet-stream')
        response['Content-Range'] = f'bytes */{size}'
        return response
    length = end - start + 1

    def chunks():
        with open(archive, 'rb') as handle:
            handle.seek(start)
            remaining = length
            while remaining:
                chunk = handle.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    response = StreamingHttpResponse(chunks(), status=206, content_type='application/octet-stream')
    response['Content-Length'] = str(length)
    response['Content-Range'] = f'bytes {start}-{end}/{size}'
    for key, value in response_headers.items():
        response[key] = value
    return response


@require_GET
def api_safety_features(request):
    from django.core.exceptions import ValidationError
    rows = SafetyMapFeature.objects.filter(enabled=True, verified_at__isnull=False)
    features = []
    for row in rows:
        try:
            row.full_clean()
        except ValidationError:
            continue
        features.append({
            'id': row.pk,
            'source_type': 'facility',
            'name': row.name,
            'name_ar': row.name_ar or row.name,
            'name_en': row.name_en or row.name,
            'category': row.category,
            'public_category': row.public_category,
            'description_ar': row.description_ar,
            'description_en': row.description_en,
            'coordinates': row.coordinates,
            'source': row.source,
            'source_url': row.source_url,
            'address': row.address,
            'official_website': row.official_website,
            'booking_url': row.booking_url,
            'phone': row.phone,
            'opening_hours': row.opening_hours,
            'facilities': row.facilities,
            'accuracy_level': row.accuracy_level,
            'verification_date': row.verified_at.date().isoformat(),
            'freshness': 'current' if (timezone.now() - row.verified_at).days <= 90 else 'stale',
            'enabled': row.enabled,
        })
    return JsonResponse({'features': features, 'note': 'Only source-labelled verified records are shown. Verify current availability on site.'})


@require_GET
def api_facilities(request):
    return api_safety_features(request)


@require_GET
def api_map_roads(request):
    rows = MapRoad.objects.filter(enabled=True).order_by('priority', 'road_type', 'name_en')
    bbox = request.GET.get('bbox', '').strip()
    bounds = None
    if bbox:
        try:
            values = [float(value) for value in bbox.split(',')]
            if len(values) != 4:
                raise ValueError
            min_lng, min_lat, max_lng, max_lat = values
            if not (MAP_LNG_MIN <= min_lng <= max_lng <= MAP_LNG_MAX and MAP_LAT_MIN <= min_lat <= max_lat <= MAP_LAT_MAX):
                raise ValueError
            bounds = (min_lng, min_lat, max_lng, max_lat)
        except (TypeError, ValueError):
            return JsonResponse({'roads': [], 'error': 'bbox must be minLng,minLat,maxLng,maxLat inside the Makkah map area.'}, status=400)

    roads = []
    updated_at = None
    for road in rows:
        try:
            road.full_clean()
        except Exception:
            continue
        points = road.geometry.get('coordinates', [])
        if bounds and not any(bounds[0] <= point[0] <= bounds[2] and bounds[1] <= point[1] <= bounds[3] for point in points):
            continue
        updated_at = max(updated_at, road.updated_at) if updated_at else road.updated_at
        roads.append({
            'road_id': road.road_id,
            'name_ar': road.name_ar,
            'name_en': road.name_en,
            'road_type': road.road_type,
            'access_type': road.access_type,
            'area': road.area,
            'geometry': road.geometry,
        })
    return JsonResponse({'roads': roads, 'updated_at': updated_at.isoformat() if updated_at else None})


@require_GET
def api_zones_status(request):
    zones_payload = []
    for z in Zone.objects.all().order_by('site_type', 'code'):
        zones_payload.append({
            'id': z.id,
            'code': z.code,
            'name_ar': z.name_ar,
            'name_en': z.name_en,
            'site_type': z.site_type,
            'center_lat': z.center_lat,
            'center_lng': z.center_lng,
            'radius_meters': z.radius_meters,
            'floor_level': z.floor_level,
            'crowd_status': 'NOT_MEASURED',
        })
    return JsonResponse({'zones': zones_payload, 'corridors': []})


@require_GET
def api_map_data(request):
    status = json.loads(api_zones_status(request).content)
    facilities = json.loads(api_safety_features(request).content)
    places = json.loads(api_visitor_places(request).content)
    roads = json.loads(api_map_roads(request).content)
    return JsonResponse({
        'zones': status.get('zones', []),
        'corridors': [],
        'facilities': facilities.get('features', []),
        'places': places.get('places', []),
        'roads': roads.get('roads', []),
        'provenance': 'siraaj_curated_records',
        'privacy': 'public layers contain no personal identifiers, QR tokens, medical data, or private locations',
    })


def api_location_ping(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST required'}, status=405)
    try:
        data = json.loads(request.body)
        raw_lat = data.get('lat')
        raw_lng = data.get('lng')
        if raw_lat is None or raw_lng is None:
            return JsonResponse({'status': 'error', 'message': 'Missing lat or lng coordinate parameters'}, status=400)
        lat = float(raw_lat)
        lng = float(raw_lng)
    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({'status': 'error', 'message': 'Invalid latitude or longitude numerical values'}, status=400)

    if not (math.isfinite(lat) and math.isfinite(lng)) or not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
        return JsonResponse({'status': 'error', 'message': 'Coordinates out of physical bounds (-90..90, -180..180)'}, status=400)

    try:
        floor_level = int(data.get('floor_level', 0))
    except (ValueError, TypeError):
        floor_level = 0

    try:
        accuracy_meters = float(data.get('accuracy_meters')) if data.get('accuracy_meters') is not None else None
        if accuracy_meters is not None and (not math.isfinite(accuracy_meters) or accuracy_meters < 0):
            return JsonResponse({'status': 'error', 'message': 'Invalid GPS accuracy'}, status=400)
    except (ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Invalid GPS accuracy'}, status=400)

    client_ts_raw = data.get('timestamp')
    now = timezone.now()
    if client_ts_raw:
        try:
            if isinstance(client_ts_raw, (int, float)):
                epoch = client_ts_raw / 1000.0 if client_ts_raw > 1e11 else client_ts_raw
                client_dt = datetime.fromtimestamp(epoch, tz=dt_timezone.utc)
            else:
                client_dt = datetime.fromisoformat(str(client_ts_raw).replace('Z', '+00:00'))
            delta = (client_dt - now).total_seconds()
            if delta > 60.0:
                return JsonResponse({'status': 'error', 'message': 'Spoofed telemetry timestamp: future time rejected'}, status=400)
            if delta < -86400.0:
                return JsonResponse({'status': 'error', 'message': 'Stale telemetry timestamp: older than 24 hours'}, status=400)
        except Exception:
            return JsonResponse({'status': 'error', 'message': 'Invalid telemetry timestamp'}, status=400)

    pilgrim = getattr(request.user, 'profile', None)
    if not pilgrim:
        return JsonResponse({'status': 'error', 'message': 'A registered pilgrim profile is required'}, status=403)

    from groups.models import LocationShareGrant
    grant = LocationShareGrant.objects.filter(
        pilgrim=pilgrim, enabled=True, consent_given=True, revoked_at__isnull=True,
        consent_timestamp__isnull=False, expires_at__gt=now,
        trip__starts_at__lte=now, trip__ends_at__gt=now,
        trip__status__in=['PLANNED', 'ACTIVE'],
        trip__group__members__pilgrim=pilgrim, trip__group__members__is_active=True,
    ).first()
    if grant is None:
        return JsonResponse({'status': 'error', 'message': 'Active trip location consent is required.'}, status=403)

    last_ping = LocationPing.objects.filter(pilgrim=pilgrim).order_by('-timestamp').first()
    if last_ping:
        elapsed = (now - last_ping.timestamp).total_seconds()
        if elapsed < MIN_PING_INTERVAL_SECONDS:
            return JsonResponse({
                'status': 'throttled',
                'message': f'Rate limit exceeded. Minimum interval {MIN_PING_INTERVAL_SECONDS}s',
                'retry_after_seconds': round(MIN_PING_INTERVAL_SECONDS - elapsed, 1),
            }, status=429)

    assigned_zone = determine_zone_for_point(lat, lng, floor_level=floor_level, max_search_radius=500.0)
    ping = LocationPing.objects.create(
        pilgrim=pilgrim,
        lat=lat,
        lng=lng,
        accuracy_meters=accuracy_meters,
        floor_level=floor_level,
        zone=assigned_zone,
    )
    from groups.pwa_views import evaluate_geofences
    evaluate_geofences(pilgrim, lat, lng)

    return JsonResponse({
        'status': 'success',
        'ping_id': ping.id,
        'zone_code': assigned_zone.code if assigned_zone else None,
        'zone_name_en': assigned_zone.name_en if assigned_zone else 'Outside Monitored Zones',
        'zone_name_ar': assigned_zone.name_ar if assigned_zone else 'خارج نطاق المشاعر المحددة',
    })


def prune_stale_location_pings(older_than_hours=24):
    cutoff = timezone.now() - timezone.timedelta(hours=older_than_hours)
    deleted_count, _ = LocationPing.objects.filter(timestamp__lt=cutoff).delete()
    return deleted_count
