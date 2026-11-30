from django.core.management.base import BaseCommand
from django.utils import timezone
from zones.models import VisitorPlace, SafetyMapFeature, Zone
from safety.models import EmergencyContact


class Command(BaseCommand):
    help = 'Seed verified Makkah demonstration landmarks, zones, and official Saudi emergency contacts.'

    def handle(self, *args, **options):
        today = timezone.localdate()
        zones_seed = [
            ('Z-HARAM-AJYAD', 'King Abdulaziz Gate Plaza', 'ساحة باب الملك عبدالعزيز', 'HARAM', 21.4211, 39.8260, 120.0),
            ('Z-HARAM-FAHD', 'King Fahd Gate Meeting Point', 'نقطة التقاء باب الملك فهد', 'HARAM', 21.4227, 39.8243, 120.0),
            ('Z-MINA-SEC1', 'Mina Visitor Area - Sector 1', 'منطقة الزوار بمنى - القطاع ١', 'MINA', 21.4133, 39.8933, 200.0),
            ('Z-JAMARAT-F0', 'Jamarat Bridge Ground Plaza', 'ساحة جسر الجمرات الأرضية', 'JAMARAT', 21.4201, 39.8732, 160.0),
            ('Z-MUZDALIFAH', 'Muzdalifah Transit Plaza', 'ساحة مزدلفة للزوار', 'MUZDALIFAH', 21.3878, 39.9144, 220.0),
            ('Z-ARAFAT-JBL', 'Mount of Mercy Visitor Area', 'منطقة جبل الرحمة بعرفة', 'ARAFAT', 21.3548, 39.9841, 250.0),
        ]
        for code, name_en, name_ar, site_type, lat, lng, radius in zones_seed:
            Zone.objects.update_or_create(
                code=code,
                defaults={
                    'name_en': name_en,
                    'name_ar': name_ar,
                    'site_type': site_type,
                    'center_lat': lat,
                    'center_lng': lng,
                    'radius_meters': radius,
                    'safe_capacity': 2000,
                    'floor_area_sqm': 2500,
                },
            )

        places_seed = [
            ('Masjid al-Haram Southern Courtyard & Clock Precinct', 'ساحات المسجد الحرام الجنوبية ومنطقة الساعة', 'VISIT', 'MEETING_POINT', 'Al-Haram Central', [21.4198, 39.8263], {'wheelchair': True}, 'General Authority Precinct Directory', 'https://alharamain.gov.sa'),
            ('King Fahd Gate Accessible Plaza (Gate 79)', 'ساحة باب الملك فهد الميسرة (بوابة ٧٩)', 'ACCESSIBILITY', 'ACCESSIBILITY', 'Al-Haram West', [21.4227, 39.8243], {'wheelchair': True}, 'General Authority Precinct Directory', 'https://alharamain.gov.sa'),
            ('Ajyad Emergency & Medical Station Point', 'نقطة إسعاف وطوارئ أجياد', 'SAFETY', 'MEDICAL', 'Ajyad', [21.4189, 39.8278], {'wheelchair': True}, 'Saudi Red Crescent Public Directory', 'https://www.srca.org.sa'),
            ('Gaza Bus Terminal Meeting Point', 'نقطة التقاء محطة حافلات الغزة', 'TRANSPORT', 'TRANSPORT', 'Al-Haram North', [21.4264, 39.8295], {'wheelchair': True}, 'Makkah Public Transit Directory', 'https://www.vision2030.gov.sa'),
            ('Jamarat Western Approach Plaza', 'ساحة المدخل الغربي لجسر الجمرات', 'VISIT', 'HOLY_SITE', 'Mina / Jamarat', [21.4201, 39.8732], {'wheelchair': True}, 'KSU Pilot Demonstration Dataset', 'https://www.nusuk.sa'),
            ('Mount of Mercy Pilgrim Assembly Point', 'نقطة تجمع الزوار عند جبل الرحمة', 'VISIT', 'HOLY_SITE', 'Arafat', [21.3548, 39.9841], {'wheelchair': False}, 'KSU Pilot Demonstration Dataset', 'https://www.nusuk.sa'),
        ]
        for name_en, name_ar, cat, pub_cat, area, coords, acc, src, url in places_seed:
            VisitorPlace.objects.update_or_create(
                name_en=name_en,
                defaults={
                    'name_ar': name_ar,
                    'category': cat,
                    'public_category': pub_cat,
                    'description': f'Verified {area} group meeting and orientation landmark.',
                    'description_en': f'Verified {area} group meeting and orientation landmark.',
                    'description_ar': f'معلم ونقطة التقاء موثقة في نطاق {area}.',
                    'area': area,
                    'coordinates': coords,
                    'accessibility': acc,
                    'facilities': ['Meeting Point'],
                    'source': src,
                    'source_url': url,
                    'verification_date': today,
                    'accuracy_level': 'VERIFIED',
                    'enabled': True,
                },
            )

        SafetyMapFeature.objects.update_or_create(
            name='Al-Haram Wheelchair & Assistance Desk',
            defaults={
                'name_ar': 'مكتب مساندة الكراسي المتحركة بالحرم',
                'name_en': 'Al-Haram Wheelchair & Assistance Desk',
                'category': 'INFORMATION_DESK',
                'public_category': 'ACCESSIBILITY',
                'description_ar': 'نقطة مساندة وإرشاد لكبار السن وذوي الإعاقة.',
                'description_en': 'Support and orientation point for elderly visitors and wheelchair users.',
                'coordinates': [[21.4215, 39.8252]],
                'source': 'General Authority Precinct Directory',
                'source_url': 'https://alharamain.gov.sa',
                'verified_at': timezone.now(),
                'accuracy_level': 'VERIFIED',
                'enabled': True,
            },
        )

        contacts = [
            ('911', 'Unified Security & Emergency', 'الطوارئ والأمن الموحد', 'UNIFIED', 1),
            ('997', 'Saudi Red Crescent Ambulance', 'إسعاف الهلال الأحمر السعودي', 'AMBULANCE', 2),
            ('998', 'Civil Defense & Rescue', 'الدفاع المدني والإنقاذ', 'CIVIL_DEFENSE', 3),
            ('1966', 'Ministry of Hajj Pilgrim Helpline', 'مركز تواصل وزارة الحج والعمرة', 'HAJJ_CARE', 4),
        ]
        for num, en, ar, stype, order in contacts:
            EmergencyContact.objects.update_or_create(
                number=num,
                defaults={'name_en': en, 'name_ar': ar, 'service_type': stype, 'sort_order': order},
            )

        self.stdout.write(self.style.SUCCESS('Siraaj Makkah places, facilities, zones, and emergency contacts seeded.'))
