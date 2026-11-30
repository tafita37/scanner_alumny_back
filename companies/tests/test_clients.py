"""
Tests de la liste des clients sans base de données : dirigeant absent et route.
Lancement : python manage.py test companies.tests.test_clients
"""
from django.test import SimpleTestCase
from django.urls import resolve, reverse

from companies.controllers import client_controller
from companies.services.clients import _dirigeant


class DirigeantTests(SimpleTestCase):
    def test_dirigeant(self):
        row = {'ceo_info__individual__first_name': 'Marc', 'ceo_info__individual__name': 'Duran'}
        self.assertEqual(_dirigeant(row), {'first_name': 'Marc', 'name': 'Duran'})

    def test_no_dirigeant(self):
        row = {'ceo_info__individual__first_name': None, 'ceo_info__individual__name': None}
        self.assertIsNone(_dirigeant(row))


class RouteTests(SimpleTestCase):
    def test_route(self):
        url = reverse('companies:client-list')
        self.assertEqual(url, '/api/companies/clients/')
        self.assertIs(resolve(url).func, client_controller.get_clients)

    def test_detail_route(self):
        url = reverse('companies:client-detail', args=[3])
        self.assertEqual(url, '/api/companies/clients/3/')
        self.assertIs(resolve(url).func, client_controller.get_client_detail)
