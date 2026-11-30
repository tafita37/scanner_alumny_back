from django.urls import path

from ..controllers import client_controller

# Préfixe : clients/
urlpatterns = [
    path('', client_controller.get_clients, name='client-list'),
]
