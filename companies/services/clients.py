"""
Liste des clients (« Portefeuille ») : chaque entreprise avec son secteur, son dirigeant, son nombre
d'audits et la date de son dernier audit. La recherche (nom, SIREN, dirigeant) se fait côté front.
"""
from django.db.models import Count, F, Max

from ..models import Company


def _dirigeant(row: dict) -> dict | None:
    """Prénom et nom du dirigeant ; None s'il n'y a pas de dirigeant."""
    if row['ceo_info__individual__name'] is None and row['ceo_info__individual__first_name'] is None:
        return None
    return {
        'first_name': row['ceo_info__individual__first_name'],
        'name': row['ceo_info__individual__name'],
    }


def list_clients() -> list[dict]:
    """Clients triés par dernier audit décroissant (ceux sans audit en dernier), puis par nom."""
    rows = (
        Company.objects
        .annotate(nb_audits=Count('audits'), dernier_audit=Max('audits__audit_date'))
        .order_by(F('dernier_audit').desc(nulls_last=True), 'company_name', 'id')
        .values(
            'id', 'siren_number', 'company_name', 'naf_code',
            'industry_id', 'industry__name',
            'ceo_info__individual__first_name', 'ceo_info__individual__name',
            'nb_audits', 'dernier_audit',
        )
    )
    return [
        {
            'id': row['id'],
            'siren_number': row['siren_number'],
            'company_name': row['company_name'],
            'naf_code': row['naf_code'],
            'secteur': {'id': row['industry_id'], 'name': row['industry__name']},
            'dirigeant': _dirigeant(row),
            'nb_audits': row['nb_audits'],
            'dernier_audit': row['dernier_audit'],
        }
        for row in rows
    ]
