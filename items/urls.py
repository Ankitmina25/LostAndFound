from django.urls import path
from . import views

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
    path('register/', views.register_view, name='register'),
    
    # REST API Endpoints
    path('api/board/', views.api_public_board, name='api_board'),
    path('api/items/<int:item_id>/matches/', views.api_item_matches, name='api_matches'),
]
