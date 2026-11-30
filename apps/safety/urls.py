from django.urls import path
from . import views

app_name = 'safety'

urlpatterns = [
    path('api/trigger-sos/', views.api_trigger_sos, name='api_trigger_sos'),
    path('api/incidents/<int:incident_id>/call-intent/', views.api_record_call_intent, name='api_call_intent'),
    path('api/resolve/<int:incident_id>/', views.api_resolve_incident_by_id, name='api_resolve_by_id'),
]
