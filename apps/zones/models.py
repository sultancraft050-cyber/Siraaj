from django.db import models
from django.core.validators import MinValueValidator
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from accounts.models import PilgrimProfile
from zones.utils import haversine_distance

# Public map plausibility bounds. These cover the live Makkah/Holy Site
# records and every existing test fixture while rejecting swapped coordinates
# and clearly out-of-region points. They are a review guard, not a navigation
# boundary.
MAP_LAT_MIN, MAP_LAT_MAX = 21.30, 21.50
MAP_LNG_MIN, MAP_LNG_MAX = 39.75, 40.10


def validate_public_map_point(latitude, longitude):
    import math
    from django.core.exceptions import ValidationError

    if latitude is None or longitude is None:
        raise ValidationError('Public map records require latitude and longitude.')
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
           for value in (latitude, longitude)):
        raise ValidationError('Public map coordinates must be finite numbers.')
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValidationError('Coordinates must be within valid latitude/longitude ranges.')
    if latitude == 0 and longitude == 0:
        raise ValidationError('The (0,0) coordinate is not a valid public map location.')
    if not MAP_LAT_MIN <= latitude <= MAP_LAT_MAX or not MAP_LNG_MIN <= longitude <= MAP_LNG_MAX:
        raise ValidationError('Coordinates are outside the supported Makkah map area.')

class Zone(models.Model):
    SITE_CHOICES = [
        ('HARAM', _('Masjid Al-Haram (Makkah)')),
        ('JAMARAT', _('Jamarat Stoning Complex')),
        ('MINA', _('Mina Camps')),
        ('MUZDALIFAH', _('Muzdalifah')),
        ('ARAFAT', _('Arafat Plain')),
    ]

    code = models.CharField(max_length=50, unique=True, db_index=True)
    name_ar = models.CharField(max_length=150)
    name_en = models.CharField(max_length=150)
    site_type = models.CharField(max_length=20, choices=SITE_CHOICES, default='HARAM')
    
    # Coordinates and geometry (circles)
    center_lat = models.FloatField()
    center_lng = models.FloatField()
    radius_meters = models.FloatField(
        default=60.0,
        validators=[MinValueValidator(1.0)],
        help_text="Radius in meters, must be at least 1.0m"
    )
    floor_level = models.IntegerField(default=0, help_text="0 for ground, 1 for first floor, etc.")
    
    # Capacity thresholds (protected against zero to prevent division-by-zero in density calculations)
    safe_capacity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        help_text="Maximum comfortable capacity in headcount (min 1)"
    )
    floor_area_sqm = models.PositiveIntegerField(
        default=1000,
        validators=[MinValueValidator(1)],
        help_text="Floor area in square meters (min 1 sqm)"
    )
    
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        validate_public_map_point(self.center_lat, self.center_lng)

    def contains_point(self, lat, lng):
        """Returns True if the lat/lng point is inside the circular zone radius"""
        dist = haversine_distance(self.center_lat, self.center_lng, lat, lng)
        return dist <= self.radius_meters

    def distance_to(self, lat, lng):
        """Returns distance in meters to a given coordinate"""
        return haversine_distance(self.center_lat, self.center_lng, lat, lng)

    def get_status(self, current_count):
        """Returns status tuple (status_code, color_code, label) based on current count and seasonality"""
        if current_count <= 0 and self.site_type in ['JAMARAT', 'MINA', 'MUZDALIFAH', 'ARAFAT']:
            return ('DORMANT', '#6c757d', _('Off-Season / Closed (خارج موسم الحج)'))

        ratio = current_count / max(self.safe_capacity, 1)
        if ratio >= 1.0:
            return ('RED', '#dc3545', _('Congested / Extreme Caution'))
        elif ratio >= 0.7:
            return ('ORANGE', '#ffc107', _('Moderate / Busy'))
        else:
            return ('GREEN', '#198754', _('Comfortable / Normal'))

    def __str__(self):
        return f"{self.name_en} ({self.code})"



class LocationPing(models.Model):
    pilgrim = models.ForeignKey(PilgrimProfile, on_delete=models.CASCADE, related_name='pings')
    lat = models.FloatField()
    lng = models.FloatField()
    accuracy_meters = models.FloatField(null=True, blank=True, help_text="Device-reported horizontal accuracy in meters")
    altitude = models.FloatField(null=True, blank=True, help_text="Barometric or GPS altitude in meters")
    floor_level = models.IntegerField(default=0, help_text="Estimated floor level (0=Ground, 1=Level 1, etc.)")
    zone = models.ForeignKey(Zone, on_delete=models.SET_NULL, null=True, blank=True, related_name='pings')
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=['timestamp']),
            models.Index(fields=['pilgrim', 'timestamp']),
            models.Index(fields=['zone', 'timestamp']),
        ]

    def __str__(self):
        return f"Ping by {self.pilgrim} at {self.timestamp.strftime('%H:%M:%S')}"



class SafetyMapFeature(models.Model):
    CATEGORIES = [(k, k.replace('_', ' ').title()) for k in (
        'TOILET', 'WATER', 'MEDICAL', 'FIRST_AID', 'WHEELCHAIR_ROUTE',
        'REST', 'ENTRANCE', 'EXIT', 'SHUTTLE', 'TRAIN', 'MEETING_POINT',
        'INFORMATION_DESK', 'EMERGENCY_EXIT', 'RESTRICTED')]
    ACCURACY_CHOICES = [('UNVERIFIED', 'Unverified'), ('APPROXIMATE', 'Approximate'), ('REVIEWED', 'Reviewed'), ('VERIFIED', 'Verified')]
    name = models.CharField(max_length=160)
    name_ar = models.CharField(max_length=160, blank=True, default='')
    name_en = models.CharField(max_length=160, blank=True, default='')
    category = models.CharField(max_length=25, choices=CATEGORIES)
    description_ar = models.TextField(blank=True, default='')
    description_en = models.TextField(blank=True, default='')
    address = models.CharField(max_length=240, blank=True, default='')
    official_website = models.URLField(blank=True, default='')
    booking_url = models.URLField(blank=True, default='')
    phone = models.CharField(max_length=40, blank=True, default='')
    opening_hours = models.CharField(max_length=240, blank=True, default='')
    facilities = models.JSONField(default=list, blank=True)
    public_category = models.CharField(max_length=30, blank=True, default='')
    accuracy_level = models.CharField(max_length=15, choices=ACCURACY_CHOICES, default='REVIEWED')
    coordinates = models.JSONField(help_text='One or more [latitude, longitude] pairs. Routes require at least two.')
    source = models.CharField(max_length=250, help_text='Survey or public dataset reference; no personal data.')
    source_url = models.URLField(blank=True, help_text='Public evidence URL; never include private credentials.')
    verified_at = models.DateTimeField(null=True, blank=True)
    enabled = models.BooleanField(default=False)

    def clean(self):
        import math
        from django.core.exceptions import ValidationError
        super().clean()
        try:
            if not self.coordinates or not isinstance(self.coordinates, list):
                raise ValueError()
            for pair in self.coordinates:
                if len(pair) != 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in pair):
                    raise ValueError()
                validate_public_map_point(pair[0], pair[1])
            if self.category == 'WHEELCHAIR_ROUTE' and len(self.coordinates) < 2:
                raise ValueError()
        except (TypeError, ValueError):
            raise ValidationError({'coordinates': 'Supply finite coordinates within valid ranges.'})
        if self.enabled and self.accuracy_level == 'UNVERIFIED':
            raise ValidationError({'accuracy_level': 'Unverified features must remain disabled.'})
        if self.enabled and (not self.source.strip() or self.verified_at is None):
            raise ValidationError('Enabled features require a source and verification timestamp.')

    def __str__(self):
        return self.name




class VisitorPlace(models.Model):
    """Source-labelled public places for visitor planning.

    This is a directory, not an inventory or booking system. Availability and
    pricing are deliberately outside the model and must be verified by visitors.
    """
    CATEGORY_CHOICES = [
        ('STAY', _('Stay')),
        ('VISIT', _('Visit')),
        ('TRANSPORT', _('Transport')),
        ('ESSENTIAL', _('Food and essentials')),
        ('ACCESSIBILITY', _('Accessibility')),
        ('SAFETY', _('Safety')),
    ]
    PUBLIC_CATEGORY_CHOICES = [
        ('HOTEL', _('Hotel')), ('RESTAURANT', _('Restaurant')), ('CAR_RENTAL', _('Car rental')),
        ('ATTRACTION', _('Attraction')), ('HOLY_SITE', _('Holy Site')), ('TRANSPORT', _('Transport')),
        ('MEDICAL', _('Medical')), ('WATER', _('Water')), ('TOILET', _('Toilet')),
        ('ACCESSIBILITY', _('Accessibility')), ('MEETING_POINT', _('Meeting point')),
        ('INFORMATION_DESK', _('Information desk')), ('EMERGENCY', _('Emergency point')),
    ]
    ACCURACY_CHOICES = [('UNVERIFIED', 'Unverified'), ('APPROXIMATE', 'Approximate'), ('REVIEWED', 'Reviewed'), ('VERIFIED', 'Verified')]
    name_ar = models.CharField(max_length=180)
    name_en = models.CharField(max_length=180)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, db_index=True)
    public_category = models.CharField(max_length=30, choices=PUBLIC_CATEGORY_CHOICES, default='ATTRACTION', db_index=True)
    description = models.TextField()
    description_ar = models.TextField(blank=True, default='')
    description_en = models.TextField(blank=True, default='')
    translations = models.JSONField(default=dict, blank=True)
    area = models.CharField(max_length=160, blank=True)
    coordinates = models.JSONField(null=True, blank=True, help_text='[latitude, longitude]')
    address = models.CharField(max_length=240, blank=True)
    accessibility = models.JSONField(default=dict, blank=True)
    facilities = models.JSONField(default=list, blank=True)
    official_website = models.URLField(blank=True, default='')
    booking_url = models.URLField(blank=True, default='')
    phone = models.CharField(max_length=40, blank=True, default='')
    opening_hours = models.CharField(max_length=240, blank=True, default='')
    source = models.CharField(max_length=250)
    source_url = models.URLField(blank=True)
    verification_date = models.DateField(null=True, blank=True, db_index=True)
    accuracy_level = models.CharField(max_length=15, choices=ACCURACY_CHOICES, default='REVIEWED')
    enabled = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category', 'name_en']
        indexes = [models.Index(fields=['enabled', 'category'])]

    def clean(self):
        import math
        from django.core.exceptions import ValidationError
        super().clean()
        if self.coordinates is not None:
            valid = (
                isinstance(self.coordinates, list) and len(self.coordinates) == 2 and
                all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                    for value in self.coordinates) and
                -90 <= self.coordinates[0] <= 90 and -180 <= self.coordinates[1] <= 180
            )
            if not valid:
                raise ValidationError({'coordinates': 'Use [latitude, longitude] with finite valid values.'})
            try:
                validate_public_map_point(self.coordinates[0], self.coordinates[1])
            except ValidationError as exc:
                raise ValidationError({'coordinates': exc.messages})
        if self.enabled:
            if self.accuracy_level == 'UNVERIFIED':
                raise ValidationError({'accuracy_level': 'Unverified places must remain disabled.'})
            if not self.coordinates:
                raise ValidationError({'coordinates': 'Enabled visitor places require coordinates.'})
            if not self.source.strip() or self.verification_date is None:
                raise ValidationError('Enabled visitor places require a source and verification date.')
            if self.verification_date > timezone.localdate():
                raise ValidationError({'verification_date': 'Verification date cannot be in the future.'})
        if self.accessibility is not None and not isinstance(self.accessibility, dict):
            raise ValidationError({'accessibility': 'Accessibility must be a JSON object.'})
        if not isinstance(self.facilities, list):
            raise ValidationError({'facilities': 'Facilities must be a list.'})
        if not isinstance(self.translations, dict):
            raise ValidationError({'translations': 'Translations must be an object keyed by language code.'})

    @property
    def is_stale(self):
        if not self.verification_date:
            return True
        return (timezone.localdate() - self.verification_date).days > 90

    def __str__(self):
        return self.name_en


class MapRoad(models.Model):
    """A bilingual, public road override maintained by Siraaj.

    Geometry is stored as GeoJSON so the academic project remains compatible
    with SQLite while exposing a standards-based LineString to MapLibre.
    Coordinates inside the GeoJSON are always [longitude, latitude].
    """
    ROAD_TYPE_CHOICES = [
        ('MAJOR', 'Major road'), ('LOCAL', 'Local road'),
        ('PEDESTRIAN', 'Pedestrian street'), ('HARAM_APPROACH', 'Haram approach'),
        ('SERVICE', 'Service road'), ('FOOTPATH', 'Footpath connection'),
        ('PARKING', 'Parking access'), ('TRANSPORT', 'Transport corridor'),
    ]
    ACCESS_TYPE_CHOICES = [
        ('PUBLIC', 'Public'), ('PEDESTRIAN_ONLY', 'Pedestrian only'),
        ('SERVICE_ACCESS', 'Service access'), ('RESTRICTED', 'Restricted'),
        ('UNKNOWN', 'Unknown'),
    ]

    road_id = models.CharField(max_length=100, unique=True, db_index=True)
    name_ar = models.CharField(max_length=180)
    name_en = models.CharField(max_length=180)
    road_type = models.CharField(max_length=20, choices=ROAD_TYPE_CHOICES, default='LOCAL', db_index=True)
    access_type = models.CharField(max_length=20, choices=ACCESS_TYPE_CHOICES, default='UNKNOWN')
    geometry = models.JSONField(help_text='GeoJSON LineString with [longitude, latitude] coordinates.')
    area = models.CharField(max_length=160, blank=True, default='')
    source = models.CharField(max_length=250)
    source_url = models.URLField(blank=True, default='')
    verification_date = models.DateField(null=True, blank=True, db_index=True)
    enabled = models.BooleanField(default=False, db_index=True)
    priority = models.PositiveSmallIntegerField(default=2, help_text='1 is highest priority; 3 is normal.')
    notes_internal = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['priority', 'road_type', 'name_en']
        indexes = [models.Index(fields=['enabled', 'road_type'])]

    def clean(self):
        import math
        from django.core.exceptions import ValidationError
        super().clean()
        errors = {}
        geometry = self.geometry
        if not isinstance(geometry, dict) or geometry.get('type') != 'LineString':
            errors['geometry'] = 'Road geometry must be a GeoJSON LineString.'
        else:
            points = geometry.get('coordinates')
            if not isinstance(points, list) or len(points) < 2:
                errors['geometry'] = 'A road needs at least two coordinate points.'
            else:
                for point in points:
                    if (not isinstance(point, list) or len(point) < 2 or
                            any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                                for v in point[:2])):
                        errors['geometry'] = 'Road coordinates must be finite [longitude, latitude] pairs.'
                        break
                    longitude, latitude = point[:2]
                    try:
                        validate_public_map_point(latitude, longitude)
                    except ValidationError:
                        errors['geometry'] = 'Road coordinates must be inside the supported Makkah visitor area.'
                        break
        if self.enabled and (not self.name_ar.strip() or not self.name_en.strip()):
            errors['name_en'] = 'Enabled roads require Arabic and English names.'
        if self.priority < 1 or self.priority > 3:
            errors['priority'] = 'Priority must be between 1 and 3.'
        if self.enabled:
            if not self.source.strip() or self.verification_date is None:
                errors['source'] = 'Enabled roads require a source and verification date.'
            if self.verification_date and self.verification_date > timezone.localdate():
                errors['verification_date'] = 'Verification date cannot be in the future.'
            if self.access_type == 'UNKNOWN':
                errors['access_type'] = 'Enabled roads need a known access type.'
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f'{self.road_id} · {self.name_en}'

