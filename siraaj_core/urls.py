from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
import zones.views
from groups import pwa_views
from accounts import push_views, guardian_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('i18n/', include('django.conf.urls.i18n')),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('safety/', include('safety.urls', namespace='safety')),
    path('zones/', include('zones.urls', namespace='zones')),
    path('groups/', include('groups.urls', namespace='groups')),
    path('api/telemetry/ping/', zones.views.api_location_ping, name='api_telemetry_ping'),
    path('app/', pwa_views.pwa_shell, name='pwa_shell'),
    path('manifest.webmanifest', pwa_views.manifest, name='manifest'),
    path('service-worker.js', pwa_views.service_worker, name='service_worker'),
    path('api/trip/current', pwa_views.current_trip, name='current_trip'),
    path('api/offline-card/', pwa_views.offline_card, name='offline_card'),
    path('api/trip/location-sharing/status', pwa_views.sharing_status, name='sharing_status'),
    path('api/trip/location-sharing/enable', pwa_views.enable_sharing, name='enable_sharing'),
    path('api/trip/location-sharing/revoke', pwa_views.revoke_sharing, name='revoke_sharing'),
    path('api/push/subscribe', push_views.subscribe_push, name='push_subscribe_root'),
    path('api/push/subscribe/<int:subscription_id>', push_views.revoke_push, name='push_revoke_root'),
    path('api/guardian/relationships', guardian_views.relationships, name='guardian_relationships_root'),
    path('api/guardian/relationships/create', guardian_views.create_relationship, name='guardian_create_root'),
    path('api/guardian/relationships/<int:relationship_id>/approve', guardian_views.approve_relationship, name='guardian_approve_root'),
    path('api/groups/<int:group_id>/live-members/', pwa_views.live_members, name='live_members_root'),
    path('api/groups/<int:group_id>/messages/', pwa_views.messages, name='messages_root'),
    path('api/groups/<int:group_id>/messages/create/', pwa_views.create_message, name='create_message_root'),
    path('api/groups/<int:group_id>/messages/<int:message_id>/attachments/', pwa_views.upload_attachment),
    path('api/groups/<int:group_id>/messages/<int:message_id>/attachment/', pwa_views.attachment),
    path('api/groups/<int:group_id>/messages/<int:message_id>/moderate/', pwa_views.moderate_message),
    path('api/groups/<int:group_id>/management/', pwa_views.group_management, name='group_management_root'),
    path('api/groups/<int:group_id>/announcements/', pwa_views.create_announcement, name='create_announcement_root'),
    path('api/groups/<int:group_id>/members/<int:member_id>/remove/', pwa_views.remove_member, name='remove_member_root'),
    path('api/groups/<int:group_id>/members/<int:member_id>/role/', pwa_views.update_member_role, name='update_member_role_root'),
    path('api/groups/<int:group_id>/rotate-code/', pwa_views.rotate_join_code, name='rotate_join_code_root'),
    path('api/groups/<int:group_id>/geofences/', pwa_views.list_geofences, name='geofences_root'),
    path('api/groups/<int:group_id>/geofences/create/', pwa_views.create_geofence, name='create_geofence_root'),
    path('api/groups/<int:group_id>/members/<int:member_id>/ping/', pwa_views.phone_ping, name='phone_ping_root'),
    path('api/geofences/<int:geofence_id>/acknowledge/', pwa_views.acknowledge_geofence, name='geofence_ack_root'),
    path('api/geofences/<int:geofence_id>/', pwa_views.update_geofence, name='geofence_update_root'),
    path('api/geofences/<int:geofence_id>/delete/', pwa_views.delete_geofence, name='geofence_delete_root'),
    path('', zones.views.landing_home, name='home'),
    path('home/', zones.views.landing_home, name='home_explicit'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / 'static')
