from django.urls import path
from django.contrib.auth import views as auth_views
from . import views
from .forms import CampusPasswordResetForm

urlpatterns = [
    # Public Notice Board & Search
    path('', views.board_view, name='board'),
    path('items/<int:item_id>/', views.item_detail_view, name='item_detail'),
    
    # Reporting Flow (<60s on mobile)
    path('report/', views.report_item_view, name='report_item'),
    
    # Claim & Verification Challenge
    path('items/<int:item_id>/claim/', views.claim_item_view, name='claim_item'),
    
    # User Profile / My Items
    path('my-items/', views.my_items_view, name='my_items'),
    
    # Security Personnel & Admin Dashboards
    path('security/', views.security_dashboard_view, name='security_dashboard'),
    path('claims/<int:claim_id>/handover/', views.execute_handover_view, name='execute_handover'),
    path('claims/<int:claim_id>/<str:decision>/', views.evaluate_claim_view, name='evaluate_claim'),
    path('items/<int:item_id>/dispose/', views.dispose_item_view, name='dispose_item'),
    
    # Reports & Analytics
    path('analytics/', views.analytics_view, name='analytics'),
    
    # Authentication
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('account/delete/', views.delete_account_view, name='delete_account'),
    path('register/', views.register_view, name='register'),
    path('register/verify/', views.student_register_verify_view, name='student_register_verify'),
    path('register/admin/', views.admin_register_view, name='admin_register'),
    path('register/admin/verify/', views.admin_register_verify_view, name='admin_register_verify'),
    path('auth/firebase/', views.firebase_login_view, name='firebase_login'),

    # Forgot / Reset Password (via django.core.mail)
    path('forgot-password/', auth_views.PasswordResetView.as_view(
        template_name='items/auth/password_reset_form.html',
        email_template_name='items/auth/password_reset_email.txt',
        subject_template_name='items/auth/password_reset_subject.txt',
        form_class=CampusPasswordResetForm,
    ), name='password_reset'),
    path('forgot-password/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='items/auth/password_reset_done.html',
    ), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='items/auth/password_reset_confirm.html',
    ), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='items/auth/password_reset_complete.html',
    ), name='password_reset_complete'),
    
    # REST API Endpoints
    path('api/board/', views.api_public_board, name='api_board'),
    path('api/items/<int:item_id>/matches/', views.api_item_matches, name='api_matches'),

    # --- Admin CRUD Operations ---
    path('manage/', views.admin_dashboard_view, name='admin_dashboard'),

    # Student Registration Requests (Admin Approval)
    path('manage/student-requests/', views.student_request_list_view, name='admin_student_request_list'),
    path('manage/student-requests/<int:pk>/approve/', views.student_request_approve_view, name='admin_student_request_approve'),
    path('manage/student-requests/<int:pk>/reject/', views.student_request_reject_view, name='admin_student_request_reject'),

    # Category CRUD
    path('manage/categories/', views.category_list_view, name='admin_category_list'),
    path('manage/categories/create/', views.category_create_view, name='admin_category_create'),
    path('manage/categories/<int:pk>/edit/', views.category_edit_view, name='admin_category_edit'),
    path('manage/categories/<int:pk>/delete/', views.category_delete_view, name='admin_category_delete'),

    # Location CRUD
    path('manage/locations/', views.location_list_view, name='admin_location_list'),
    path('manage/locations/create/', views.location_create_view, name='admin_location_create'),
    path('manage/locations/<int:pk>/edit/', views.location_edit_view, name='admin_location_edit'),
    path('manage/locations/<int:pk>/delete/', views.location_delete_view, name='admin_location_delete'),

    # Item CRUD (Admin)
    path('manage/items/', views.admin_item_list_view, name='admin_item_list'),
    path('manage/items/<int:pk>/edit/', views.admin_item_edit_view, name='admin_item_edit'),
    path('manage/items/<int:pk>/delete/', views.admin_item_delete_view, name='admin_item_delete'),
]
