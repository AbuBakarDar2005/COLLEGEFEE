"""
URL patterns for the core application.
"""
from django.urls import path
from core import views

app_name = 'core'

urlpatterns = [
    # Public Website & Authentication
    path('', views.public_home_view, name='home'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('verify/', views.public_challan_verify_view, name='public_verify'),
    path('health/', views.health_check_view, name='health_check'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Student Management
    path('students/', views.student_list_view, name='student_list'),
    path('students/add/', views.student_create_view, name='student_create'),
    path('students/<int:pk>/', views.student_detail_view, name='student_detail'),
    path('students/<int:pk>/edit/', views.student_edit_view, name='student_edit'),
    path('students/<int:pk>/deactivate/', views.student_deactivate_view, name='student_deactivate'),
    path('students/import/', views.student_import_csv_view, name='student_import'),

    # Program Management
    path('programs/', views.program_list_view, name='program_list'),
    path('programs/add/', views.program_create_view, name='program_create'),
    path('programs/<int:pk>/edit/', views.program_edit_view, name='program_edit'),

    # Term Management
    path('terms/', views.term_list_view, name='term_list'),
    path('terms/add/', views.term_create_view, name='term_create'),
    path('terms/<int:pk>/set-current/', views.term_set_current_view, name='term_set_current'),

    # Audit Log (Principal only)
    path('audit-log/', views.audit_log_view, name='audit_log'),
]
