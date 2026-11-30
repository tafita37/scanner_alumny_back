"""
Tests de la liste des clients sans base de données : dirigeant absent et route.
Lancement : python manage.py test companies.tests.test_clients
"""
from django.test import SimpleTestCase
from django.urls import resolve, reverse

from companies.controllers import client_controller
from companies.serializers import CeoContactUpdateSerializer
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

    def test_update_route(self):
        url = reverse('companies:client-update', args=[3])
        self.assertEqual(url, '/api/companies/clients/3/update/')
        self.assertIs(resolve(url).func, client_controller.update_client_ceo)


class CeoContactUpdateSerializerTests(SimpleTestCase):
    def validate(self, data):
        serializer = CeoContactUpdateSerializer(data=data, partial=True)
        serializer.is_valid()
        return serializer

    def test_partial_and_other_fields_ignored(self):
        serializer = self.validate({'phone_number': ' 06 12 44 87 20 ', 'company_name': 'X', 'naf_code': 'Y'})
        self.assertEqual(serializer.validated_data, {'phone_number': '06 12 44 87 20'})

    def test_email_lowercased(self):
        serializer = self.validate({'email': 'M.Duran@BatiDuran.fr'})
        self.assertEqual(serializer.validated_data, {'email': 'm.duran@batiduran.fr'})

    def test_invalid_email(self):
        self.assertEqual(self.validate({'email': 'pas-un-email'}).errors,
                         {'email': ['Saisissez une adresse e-mail valide.']})

    def test_too_long_phone(self):
        self.assertEqual(self.validate({'phone_number': '0' * 51}).errors,
                         {'phone_number': ['Assurez-vous que ce champ ne comporte pas plus de 50 caractères.']})

    def test_blank_email(self):
        self.assertEqual(self.validate({'email': ''}).errors, {'email': ['Ce champ ne peut pas être vide.']})
