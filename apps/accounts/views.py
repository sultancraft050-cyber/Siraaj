import base64
import io
import json
import qrcode
from django.shortcuts import render, redirect
from django.http import HttpResponse
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone
from .models import PilgrimProfile
from groups.models import GroupMembership
from safety.models import EmergencyContact


@login_required(login_url='/accounts/login/')
def pilgrim_portal(request):
    profile = getattr(request.user, 'profile', None)
    if profile is None:
        return HttpResponse('A pilgrim profile is required.', status=404)

    membership = (
        GroupMembership.objects.filter(pilgrim=profile, is_active=True)
        .select_related('group', 'group__leader', 'group__leader__user')
        .first()
    )
    group = membership.group if membership else None
    emergency_numbers = EmergencyContact.objects.all()[:4]

    qr_data_uri = ''
    if profile.qr_code_payload:
        buf = io.BytesIO()
        qrcode.make(json.dumps({'type': 'SIRAAJ_SAFETY_CARD', 'version': 1, 'token': profile.qr_code_payload})).save(buf, format='PNG')
        qr_data_uri = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')

    return render(request, 'accounts/pilgrim_portal.html', {
        'profile': profile,
        'group': group,
        'qr_data_uri': qr_data_uri,
        'emergency_numbers': emergency_numbers,
    })


def register_view(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        language = request.POST.get('language', 'ar')
        nationality = request.POST.get('nationality', 'Saudi Arabia')
        try:
            age = int(request.POST.get('age', 35))
        except (TypeError, ValueError):
            return HttpResponse('Invalid age.', status=400)
        gender = request.POST.get('gender', 'M')
        is_wheelchair = request.POST.get('is_wheelchair_user') == 'on'
        chronic = request.POST.get('chronic_condition', 'NONE')
        blood_type = request.POST.get('blood_type', 'O+')
        em_name = request.POST.get('emergency_contact_name', '').strip()
        em_phone = request.POST.get('emergency_contact_phone', '').strip()
        consent = request.POST.get('consent_given') == 'on'
        password = request.POST.get('password', '')

        if not username or len(password) < 12 or not consent:
            return HttpResponse('Username, a password of at least 12 characters, and explicit consent are required.', status=400)
        if not 5 <= age <= 110:
            return HttpResponse('Age must be between 5 and 110.', status=400)
        if User.objects.filter(username=username).exists():
            return HttpResponse('Username is already registered.', status=409)

        with transaction.atomic():
            user = User.objects.create_user(
                username=username, password=password,
                first_name=first_name, last_name=last_name, email=email,
            )
            PilgrimProfile.objects.create(
                user=user, role='pilgrim', phone=phone,
                language=language, nationality=nationality, age=age, gender=gender,
                is_wheelchair_user=is_wheelchair, chronic_condition=chronic,
                blood_type=blood_type, emergency_contact_name=em_name,
                emergency_contact_phone=em_phone, consent_given=True,
                consent_timestamp=timezone.now(),
            )

        login(request, user)
        return redirect('accounts:pilgrim_portal')

    return render(request, 'accounts/register.html', {
        'chronic_choices': PilgrimProfile.CHRONIC_CHOICES,
        'language_choices': PilgrimProfile.LANGUAGE_CHOICES,
    })


@login_required(login_url='/accounts/login/')
def profile_view(request):
    profile = getattr(request.user, 'profile', None)
    if profile is None:
        return HttpResponse('A pilgrim profile is required.', status=404)

    if request.method == 'POST':
        profile.language = request.POST.get('language', profile.language)
        profile.phone = request.POST.get('phone', profile.phone)
        try:
            profile.age = int(request.POST.get('age', profile.age))
        except (TypeError, ValueError):
            return HttpResponse('Invalid age.', status=400)
        if not 5 <= profile.age <= 110:
            return HttpResponse('Age must be between 5 and 110.', status=400)
        profile.is_wheelchair_user = request.POST.get('is_wheelchair_user') == 'on'
        profile.chronic_condition = request.POST.get('chronic_condition', profile.chronic_condition)
        profile.emergency_contact_name = request.POST.get('emergency_contact_name', profile.emergency_contact_name)
        profile.emergency_contact_phone = request.POST.get('emergency_contact_phone', profile.emergency_contact_phone)
        profile.consent_given = request.POST.get('consent_given') == 'on'
        profile.consent_timestamp = timezone.now() if profile.consent_given else None
        profile.save()
        return redirect('accounts:profile')

    return render(request, 'accounts/profile.html', {
        'profile': profile,
        'chronic_choices': PilgrimProfile.CHRONIC_CHOICES,
        'language_choices': PilgrimProfile.LANGUAGE_CHOICES,
    })
