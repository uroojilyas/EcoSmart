from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('api/defaults/', views.defaults, name='api-defaults'),
    path('api/report/', views.report, name='api-report'),
    path('api/target/', views.target, name='api-target'),
    path('api/forecast/', views.forecast, name='api-forecast'),
    path('api/readings/', views.readings, name='api-readings'),
    path('api/load/', views.load, name='api-load'),
    path('api/schedule/', views.schedule, name='api-schedule'),
    path('api/calibrate/', views.calibrate, name='api-calibrate'),
    path('api/lab/', views.lab, name='api-lab'),
]