"""
Clients (entreprises auditées), calculés à chaque appel (rien n'est enregistré, aucun appel au LLM).

- Liste (« Portefeuille ») : chaque entreprise avec son secteur, son dirigeant, son nombre d'audits
  et la date de son dernier audit. La recherche (nom, SIREN, dirigeant) se fait côté front.
- Fiche : identité de l'entreprise et historique de ses audits. Statut, étape, perte annuelle et
  score de santé viennent des mêmes fonctions que le tableau de bord, pour que les chiffres soient
  identiques sur les deux pages.
- Rafraîchissement depuis l'INSEE : raison sociale, code NAF, commune et catégorie juridique. Le
  secteur Alumny, le dirigeant et les chiffres des audits (effectif, CA, bénéfice) ne sont pas touchés.
"""
from django.db import transaction
from django.db.models import Count, F, Max

from ..controllers.audit_controller import fetchCity, save_city
from ..controllers.company_controller import fetchSiretSociety, format_insee_companies
from ..models import Audit, City, Company, CompanyType
from .dashboard import _loss_and_score, audit_status, audit_step
from .indicators import latest_extractions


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


def _dirigeant_detail(company: Company) -> dict | None:
    """Coordonnées du dirigeant ; None s'il n'y a pas de dirigeant."""
    ceo_info = company.ceo_info
    if ceo_info is None:
        return None
    return {
        'first_name': ceo_info.individual.first_name,
        'name': ceo_info.individual.name,
        'job_title': ceo_info.job_title,
        'email': ceo_info.email,
        'phone_number': ceo_info.phone_number,
    }


def _audit_summary(audit: Audit) -> dict:
    """Une ligne de l'historique des dossiers (sans le secteur, commun à tous les audits du client)."""
    loss, score = _loss_and_score(audit, latest_extractions(audit))
    return {
        'audit_id': audit.id,
        'siret_number': audit.siret_number,
        'audit_date': audit.audit_date,
        'publication_year': audit.publication_year,
        'head_count': audit.head_count,
        'revenue': audit.revenue,
        'profit': audit.profit,
        'statut': audit_status(audit.remaining_step),
        'etape': audit_step(audit.remaining_step),
        'perte_annuelle': loss['valeur'] if loss is not None else None,
        'perte_partielle': loss['partielle'] if loss is not None and loss['valeur'] is not None else False,
        'score_sante': score,
    }


def get_client(company_id: int) -> dict | None:
    """Fiche du client ; None s'il n'existe pas. Audits du plus récent au plus ancien."""
    company = (
        Company.objects
        .select_related('industry', 'company_type', 'city', 'ceo_info__individual')
        .filter(pk=company_id)
        .first()
    )
    if company is None:
        return None
    audits = (
        Audit.objects
        .filter(company=company)
        .select_related('company__industry')
        .order_by('-audit_date', '-id')
    )
    return {
        'id': company.id,
        'siren_number': company.siren_number,
        'company_name': company.company_name,
        'naf_code': company.naf_code,
        'creation_date': company.creation_date,
        'secteur': {'id': company.industry.id, 'name': company.industry.name},
        'company_type': {'code': company.company_type.code, 'label': company.company_type.label},
        'city': {
            'name': company.city.name,
            'code_insee': company.city.code_insee,
            'department_code': company.city.department_code,
        },
        'dirigeant': _dirigeant_detail(company),
        'audits': [_audit_summary(audit) for audit in audits],
    }


class InseeUnavailableError(Exception):
    """L'INSEE n'a pas répondu (ou a renvoyé une erreur)."""


class SirenNotFoundError(Exception):
    """L'INSEE ne connaît aucun établissement pour ce SIREN."""


def _find_city(code_insee: str) -> City | None:
    """Commune par code INSEE, créée via l'API Géo si elle n'est pas en base ; None si introuvable."""
    city = City.objects.filter(code_insee=code_insee).first()
    if city is not None:
        return city
    data = fetchCity(code_insee)
    return save_city(data) if data else None


def refresh_client(company: Company) -> list[dict]:
    """
    Met à jour la raison sociale, le code NAF, la commune et la catégorie juridique du client
    d'après l'établissement siège renvoyé par l'INSEE ; renvoie la liste des modifications
    ({champ, avant, apres}, vide si rien n'a changé). Une commune ou une catégorie juridique
    introuvable (ni en base, ni via l'API Géo pour la commune) laisse la valeur actuelle.
    Lève InseeUnavailableError si l'INSEE ne répond pas, SirenNotFoundError s'il ne connaît pas le SIREN.
    """
    data = fetchSiretSociety(company.siren_number, 1)
    if data is None:
        raise InseeUnavailableError
    etablissements = [e for e in data.get('etablissements', []) if e.get('siren') == company.siren_number]
    if not etablissements:
        raise SirenNotFoundError
    data = {**data, 'etablissements': etablissements[:1]}

    type_code = etablissements[0]['uniteLegale'].get('categorieJuridiqueUniteLegale')
    company_type = CompanyType.objects.filter(code=type_code).first() if type_code else None
    insee = format_insee_companies(data, {company_type.code: company_type.label} if company_type else {})[0]

    changes, fields = [], []

    def change(field, before, after, value):
        changes.append({'champ': field, 'avant': before, 'apres': after})
        setattr(company, field, value)
        fields.append(field)

    with transaction.atomic():
        for field in ('company_name', 'naf_code'):
            value = insee[field]
            if value and value != getattr(company, field):
                change(field, getattr(company, field), value, value)

        code_insee = insee['city_code_insee']
        if code_insee and code_insee != company.city.code_insee:
            city = _find_city(code_insee)
            if city is not None:
                change('city', company.city.name, city.name, city)

        if company_type is not None and company_type.id != company.company_type_id:
            change('company_type', company.company_type.label, company_type.label, company_type)

        if fields:
            company.save(update_fields=fields)
    return changes
