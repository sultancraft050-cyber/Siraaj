import json
import math
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.utils import timezone
from .models import SosIncident, SosCallIntent
from zones.models import Zone
from accounts.models import AuditLog, NotificationEvent
from groups.models import GroupMembership, LocationShareGrant
from services.push import send_notification

staff_required = user_passes_test(lambda u: u.is_authenticated and u.is_staff, login_url='/accounts/login/')


@login_required(login_url='/accounts/login/')
@require_POST
def api_trigger_sos(request):
    try:
        data = json.loads(request.body or '{}')
    except (TypeError, ValueError, json.JSONDecodeError):
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)
    try:
        category = data.get('category', 'GENERAL')
        if data.get('lat') is None or data.get('lng') is None:
            return JsonResponse({'status': 'error', 'message': 'A device location is required; no fallback location is used.'}, status=400)
        lat = float(data.get('lat'))
        lng = float(data.get('lng'))
    except (TypeError, ValueError):
        return JsonResponse({'status': 'error', 'message': 'Invalid emergency payload.'}, status=400)

    valid_categories = {choice[0] for choice in SosIncident.CATEGORY_CHOICES}
    if category not in valid_categories:
        return JsonResponse({'status': 'error', 'message': 'Invalid emergency category.'}, status=400)
    if not (math.isfinite(lat) and math.isfinite(lng)) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return JsonResponse({'status': 'error', 'message': 'Invalid coordinates.'}, status=400)

    emergency_number = '997' if category in {'MEDICAL', 'HEAT'} else ('998' if category == 'CRUSH' else '911')
    pilgrim = getattr(request.user, 'profile', None)
    if pilgrim is None or pilgrim.role != 'pilgrim':
        return JsonResponse({'status': 'error', 'message': 'A pilgrim account is required.'}, status=403)

    idempotency_key = str(data.get('idempotency_key', '')).strip()[:64]
    if idempotency_key:
        prior = SosIncident.objects.filter(pilgrim=pilgrim, idempotency_key=idempotency_key).first()
        if prior:
            return JsonResponse({
                'status': 'duplicate',
                'incident_id': prior.id,
                'emergency_number': prior.called_number,
                'emergency_call_url': f'tel:{prior.called_number}',
                'group_leader_phone': '',
                'group_leader_call_url': None,
                'call_confirmation_required': True,
                'call_disclaimer': 'Your phone will open its call screen. Siraaj cannot verify that the call was answered.',
            })

    battery_level = None
    try:
        if data.get('battery_level') is not None:
            battery_level = int(data.get('battery_level'))
    except (ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Invalid battery level.'}, status=400)
    if battery_level is not None and not 0 <= battery_level <= 100:
        return JsonResponse({'status': 'error', 'message': 'Invalid battery level.'}, status=400)

    membership = GroupMembership.objects.filter(pilgrim=pilgrim, is_active=True).select_related('group__leader__user').first()
    leader_phone = membership.group.leader.phone if membership else ''
    leader_phone = ''.join(ch for ch in leader_phone if ch.isdigit() or ch == '+')

    zone = next((z for z in Zone.objects.all() if z.contains_point(lat, lng)), None)
    fifteen_mins_ago = timezone.now() - timezone.timedelta(minutes=15)
    existing_incident = SosIncident.objects.filter(
        pilgrim=pilgrim, status__in=['OPEN', 'RESPONDING'], created_at__gte=fifteen_mins_ago
    ).first()

    is_plausible_location = (21.30 <= lat <= 21.60) and (39.70 <= lng <= 40.15)
    plausibility_tag = '' if is_plausible_location else '[PLAUSIBILITY_WARNING: Coords outside Holy Sites]'
    notes_text = f'SOS recorded for manual call to {emergency_number}. {plausibility_tag}'.strip()

    if existing_incident:
        existing_incident.lat = lat
        existing_incident.lng = lng
        existing_incident.zone = zone
        if battery_level is not None:
            existing_incident.battery_level = battery_level
        existing_incident.save()
        return JsonResponse({
            'status': 'updated',
            'incident_id': existing_incident.id,
            'message': 'Existing active SOS incident coordinates updated.',
            'category': existing_incident.get_category_display(),
            'zone': zone.name_en if zone else 'Makkah Area',
            'created_at': existing_incident.created_at.strftime('%H:%M:%S'),
            'emergency_number': emergency_number,
            'emergency_call_url': f'tel:{emergency_number}',
            'group_leader_phone': leader_phone,
            'group_leader_call_url': f'tel:{leader_phone}' if leader_phone else None,
            'call_confirmation_required': True,
            'call_disclaimer': 'Your phone will open its call screen. Siraaj cannot verify that the call was answered.',
        })

    incident = SosIncident.objects.create(
        pilgrim=pilgrim,
        category=category,
        lat=lat,
        lng=lng,
        zone=zone,
        battery_level=battery_level,
        called_number=emergency_number,
        status='OPEN',
        notes=notes_text,
        idempotency_key=idempotency_key,
    )

    recipients = (
        GroupMembership.objects.filter(group__members__pilgrim=pilgrim, group__members__is_active=True, is_active=True)
        .exclude(pilgrim=pilgrim)
        .select_related('pilgrim__user')
        .distinct()
    )
    for m in recipients:
        active_grant = LocationShareGrant.objects.filter(
            pilgrim=m.pilgrim, trip__group=m.group, enabled=True, consent_given=True,
            revoked_at__isnull=True, expires_at__gt=timezone.now(),
        ).exists()
        if not active_grant:
            continue
        event = NotificationEvent.objects.create(
            recipient=m.pilgrim.user,
            event_type='SOS',
            payload={'title': 'Siraaj SOS', 'body': f'Group member requested help ({category}).', 'data': {'incident_id': incident.id}},
        )
        send_notification(event)

    return JsonResponse({
        'status': 'success',
        'incident_id': incident.id,
        'category': incident.get_category_display(),
        'zone': zone.name_en if zone else 'Makkah Area',
        'created_at': incident.created_at.strftime('%H:%M:%S'),
        'emergency_number': emergency_number,
        'emergency_call_url': f'tel:{emergency_number}',
        'group_leader_phone': leader_phone,
        'group_leader_call_url': f'tel:{leader_phone}' if leader_phone else None,
        'call_confirmation_required': True,
        'call_disclaimer': 'Your phone will open its call screen. Siraaj cannot verify that the call was answered.',
    })


@login_required(login_url='/accounts/login/')
@require_POST
def api_record_call_intent(request, incident_id):
    incident = get_object_or_404(SosIncident, id=incident_id)
    profile = getattr(request.user, 'profile', None)
    if not request.user.is_staff and (profile is None or incident.pilgrim_id != profile.id):
        return JsonResponse({'status': 'error', 'message': 'You cannot confirm a call for this incident.'}, status=403)
    if not incident.called_number:
        return JsonResponse({'status': 'error', 'message': 'No emergency number is assigned.'}, status=400)
    row = SosCallIntent.objects.create(incident=incident, requested_by=request.user, number=incident.called_number)
    AuditLog.objects.create(
        user=request.user,
        action='SOS_CALL_INTENT',
        target=f'Incident #{incident.id} number {incident.called_number}',
        ip_address=request.META.get('REMOTE_ADDR'),
    )
    return JsonResponse({
        'status': 'recorded',
        'call_intent_id': row.id,
        'call_url': f'tel:{incident.called_number}',
        'message': 'Call handoff recorded; your phone will open the dialer.',
    })


@staff_required
@require_POST
def api_resolve_incident_by_id(request, incident_id):
    with transaction.atomic():
        incident = get_object_or_404(SosIncident.objects.select_for_update(), id=incident_id)
        if incident.status == 'RESOLVED':
            return JsonResponse({'status': 'already_resolved', 'incident_id': incident.id})
        incident.status = 'RESOLVED'
        incident.resolved_at = timezone.now()
        incident.save(update_fields=['status', 'resolved_at'])
        AuditLog.objects.create(
            user=request.user,
            action='RESOLVE_INCIDENT',
            target=f'Incident #{incident.id}',
            ip_address=request.META.get('REMOTE_ADDR'),
        )
    return JsonResponse({'status': 'resolved', 'incident_id': incident.id})
