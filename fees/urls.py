"""
URL routes for the fees application.
"""
from django.urls import path
from fees import views

app_name = 'fees'

urlpatterns = [
    # Dashboard
    path('dashboard/', views.dashboard_view, name='dashboard'),

    # Challan Management
    path('challans/', views.challan_list_view, name='challan_list'),
    path('challans/generate/single/', views.challan_generate_single_view, name='challan_generate_single'),
    path('challans/generate/bulk/', views.challan_generate_bulk_view, name='challan_generate_bulk'),
    path('challans/<int:pk>/', views.challan_detail_view, name='challan_detail'),
    path('challans/<int:pk>/pdf/', views.challan_pdf_view, name='challan_pdf'),
    path('challans/batch-pdf/', views.challan_batch_pdf_view, name='challan_batch_pdf'),

    # Payment Recording & Reversal
    path('payments/', views.payment_record_view, name='payment_record'),
    path('payments/<int:pk>/receipt-pdf/', views.payment_receipt_pdf_view, name='payment_receipt_pdf'),
    path('payments/<int:pk>/reverse/', views.payment_reverse_view, name='payment_reverse'),

    # Concessions
    path('concessions/', views.concession_list_view, name='concession_list'),
    path('concessions/apply/', views.concession_create_view, name='concession_create'),
    path('concessions/<int:pk>/review/', views.concession_review_view, name='concession_review'),

    # Fine Waiver & Installments
    path('challans/<int:challan_id>/waive-fine/', views.fine_waiver_create_view, name='fine_waiver_create'),
    path('challans/<int:challan_id>/split-installments/', views.installment_plan_create_view, name='installment_plan_create'),
    path('installments/<int:plan_id>/approve/', views.installment_plan_approve_view, name='installment_plan_approve'),

    # Bank Reconciliation
    path('bank-reconciliation/', views.bank_statement_list_view, name='bank_statement_list'),
    path('bank-reconciliation/upload/', views.bank_statement_upload_view, name='bank_statement_upload'),
    path('bank-reconciliation/<int:pk>/', views.bank_statement_detail_view, name='bank_statement_detail'),

    # Defaulters & Dues
    path('defaulters/', views.defaulters_list_view, name='defaulters_list'),
    path('defaulters/export/excel/', views.defaulters_export_excel_view, name='defaulters_export_excel'),
    path('defaulters/export/pdf/', views.defaulters_export_pdf_view, name='defaulters_export_pdf'),

    # Student Portal (Strictly student role)
    path('student/portal/', views.student_portal_view, name='student_portal'),
    path('student/statement-pdf/', views.student_statement_pdf_view, name='student_statement_pdf'),

    # Reports
    path('reports/daily-collection/', views.report_daily_collection_view, name='report_daily_collection'),
    path('reports/monthly-collection/', views.report_monthly_collection_view, name='report_monthly_collection'),
    path('reports/program-semester/', views.report_program_semester_view, name='report_program_semester'),
    path('reports/headwise-income/', views.report_headwise_income_view, name='report_headwise_income'),
    path('reports/concessions/', views.report_concession_view, name='report_concession'),
    path('reports/day-end-closing/', views.report_day_end_closing_view, name='report_day_end_closing'),

    # Fee Structure Configuration
    path('fee-structures/', views.fee_structure_list_view, name='fee_structure_list'),
    path('fee-structures/add/', views.fee_structure_create_view, name='fee_structure_create'),
    path('fee-structures/<int:pk>/edit/', views.fee_structure_edit_view, name='fee_structure_edit'),
    path('bank-config/', views.college_bank_config_view, name='bank_config'),
]
