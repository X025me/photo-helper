"""
URL configuration for dvphoto app.
"""
from django.urls import path
from .views import (
    DVPhotoValidateView,
    DVPhotoFinalizeView,
    DVPhotoValidateV2View,
    StandardsListView,
    StandardDetailView,
    TuningFeedbackView,
    TuningStatisticsView,
    TuningExportView
)

app_name = 'dvphoto'

urlpatterns = [
    # Legacy endpoints
    path('validate/', DVPhotoValidateView.as_view(), name='validate'),
    path('finalize/', DVPhotoFinalizeView.as_view(), name='finalize'),
    
    # V2 standards-based endpoint
    path('validate-v2/', DVPhotoValidateV2View.as_view(), name='validate-v2'),
    
    # Standards API
    path('standards/', StandardsListView.as_view(), name='standards-list'),
    path('standards/<str:name>/', StandardDetailView.as_view(), name='standard-detail'),
    
    # Tuning API
    path('tuning/feedback/', TuningFeedbackView.as_view(), name='tuning-feedback'),
    path('tuning/statistics/', TuningStatisticsView.as_view(), name='tuning-statistics'),
    path('tuning/export/', TuningExportView.as_view(), name='tuning-export'),
]

