from django.urls import path

from ..controllers import client_controller

# Préfixe : clients/
urlpatterns = [
    path('', client_controller.get_clients, name='client-list'),
    path('<int:pk>/', client_controller.get_client_detail, name='client-detail'),
    path('<int:pk>/update/', client_controller.update_client_ceo, name='client-update'),
    path('<int:pk>/refresh/', client_controller.refresh_client_from_insee, name='client-refresh'),
]
