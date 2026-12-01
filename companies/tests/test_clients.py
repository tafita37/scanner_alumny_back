"""
Tests des clients sans base de données : dirigeant absent, routes, validation des coordonnées du
dirigeant et erreurs INSEE du rafraîchissement (INSEE simulé).
Lancement : python manage.py test companies.tests.test_clients
"""
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse

from companies.controllers import client_controller, company_controller
from companies.models import Company
from companies.serializers import CeoContactUpdateSerializer
from companies.services.clients import InseeUnavailableError, SirenNotFoundError, _dirigeant, refresh_client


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

    def test_refresh_route(self):
        url = reverse('companies:client-refresh', args=[3])
        self.assertEqual(url, '/api/companies/clients/3/refresh/')
        self.assertIs(resolve(url).func, client_controller.refresh_client_from_insee)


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


class FetchSiretSocietyTests(SimpleTestCase):
    def fetch(self, status_code):
        response = mock.Mock(status_code=status_code, json=lambda: {'etablissements': [{'siren': '1'}]})
        with mock.patch.object(company_controller.requests, 'get', return_value=response):
            return company_controller.fetchSiretSociety('812456789', 1)

    def test_unknown_siren_gives_empty_list(self):
        self.assertEqual(self.fetch(404), {'etablissements': []})

    def test_other_error_gives_none(self):
        self.assertIsNone(self.fetch(500))

    def test_ok(self):
        self.assertEqual(self.fetch(200), {'etablissements': [{'siren': '1'}]})


class RefreshErrorsTests(SimpleTestCase):
    def refresh(self, insee_data):
        with mock.patch('companies.services.clients.fetchSiretSociety', return_value=insee_data):
            return refresh_client(Company(siren_number='812456789'))

    def test_insee_unavailable(self):
        with self.assertRaises(InseeUnavailableError):
            self.refresh(None)

    def test_siren_not_found(self):
        with self.assertRaises(SirenNotFoundError):
            self.refresh({'etablissements': []})

    def test_other_siren_is_ignored(self):
        with self.assertRaises(SirenNotFoundError):
            self.refresh({'etablissements': [{'siren': '999999999'}]})
