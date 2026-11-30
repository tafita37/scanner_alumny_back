import json
import math
import re
from datetime import date

from rest_framework import serializers

from .metier.question import StatutQuestion, TypeReponse
from .models import Company, CompanyType, Individual, Industry

SIREN_LENGTH = 9
SIRET_LENGTH = 14
MAX_TEXT_ANSWER_LENGTH = 5000
ISO_DATE = re.compile(r'\d{4}-\d{2}-\d{2}')


def validate_digits(value, length, label):
    value = ''.join(value.split())
    if not value.isdigit() or len(value) != length:
        raise serializers.ValidationError(f'Le {label} doit contenir exactement {length} chiffres.')
    return value


class IndustrySerializer(serializers.ModelSerializer):
    """Champs modifiables d'un secteur (l'unicité du nom est vérifiée automatiquement)."""

    class Meta:
        model = Industry
        fields = ['name', 'description']


class SiretSearchSerializer(serializers.Serializer):
    """
    Début de SIRET saisi par l'utilisateur (les espaces sont ignorés : « 812 456 » = « 812456 »).
    Seuls les 9 premiers chiffres (le SIREN) servent à la recherche : la partie NIC
    d'un SIRET complet est ignorée.
    """

    siret = serializers.CharField(max_length=20)

    def validate_siret(self, value):
        value = ''.join(value.split())
        if not value.isdigit():
            raise serializers.ValidationError('Le SIRET ne doit contenir que des chiffres.')
        if not 3 <= len(value) <= 14:
            raise serializers.ValidationError('Saisis entre 3 et 14 chiffres.')
        return value[:SIREN_LENGTH]


class CeoSaveSerializer(serializers.Serializer):
    """Dirigeant : la personne (nom, prénom) et ses coordonnées pour cette fonction."""

    name = serializers.CharField(max_length=100)
    first_name = serializers.CharField(max_length=100)
    email = serializers.EmailField(max_length=50)
    phone_number = serializers.CharField(max_length=50)
    job_title = serializers.CharField(max_length=50)

    def validate_email(self, value):
        return value.lower()

    def validate(self, data):
        # Une personne est retrouvée par son email : son téléphone ne doit pas
        # déjà appartenir à quelqu'un d'autre (unique en base).
        if Individual.objects.filter(phone_number=data['phone_number']).exclude(email=data['email']).exists():
            raise serializers.ValidationError({'phone_number': 'Ce téléphone appartient déjà à une autre personne.'})
        return data


CEO_CONTACT_ERRORS = {
    'blank': 'Ce champ ne peut pas être vide.',
    'null': 'Ce champ ne peut pas être nul.',
    'invalid': 'Saisissez une valeur valide.',
    'max_length': 'Assurez-vous que ce champ ne comporte pas plus de {max_length} caractères.',
}


class CeoContactUpdateSerializer(serializers.Serializer):
    """
    Coordonnées du dirigeant modifiables depuis la fiche client (PATCH partiel : les deux champs
    sont optionnels). Tout autre champ envoyé est ignoré. Messages en français, quelle que soit
    la langue du projet.
    """

    email = serializers.EmailField(
        max_length=50, required=False,
        error_messages={**CEO_CONTACT_ERRORS, 'invalid': 'Saisissez une adresse e-mail valide.'},
    )
    phone_number = serializers.CharField(max_length=50, required=False, error_messages=CEO_CONTACT_ERRORS)

    def validate_email(self, value):
        return value.lower()


class CompanySaveSerializer(serializers.Serializer):
    """
    Entreprise de l'audit, retrouvée par son SIREN. Les autres champs ne servent
    (et ne sont obligatoires) que si elle n'est pas encore en base.
    `city` = code INSEE de la commune (créée via geo.api.gouv.fr si inconnue), `company_type` = libellé de la catégorie juridique,
    `industry` = id du secteur (mêmes valeurs que celles renvoyées par la recherche).
    """

    siren_number = serializers.CharField()
    company_name = serializers.CharField(max_length=255, required=False)
    naf_code = serializers.CharField(max_length=6, required=False)
    creation_date = serializers.DateField(required=False)
    industry = serializers.PrimaryKeyRelatedField(
        queryset=Industry.objects.all(), required=False,
        error_messages={'does_not_exist': 'Secteur introuvable.'},
    )
    city = serializers.CharField(min_length=5, max_length=5, required=False)
    company_type = serializers.SlugRelatedField(
        slug_field='label', queryset=CompanyType.objects.all(), required=False,
        error_messages={'does_not_exist': 'Catégorie juridique introuvable.'},
    )

    def validate_siren_number(self, value):
        return validate_digits(value, SIREN_LENGTH, 'SIREN')


class AuditFieldsSerializer(serializers.Serializer):
    """Colonnes de l'audit (un SIRET déjà audité est mis à jour, pas dupliqué)."""

    siret_number = serializers.CharField()
    head_count = serializers.IntegerField(min_value=0)
    revenue = serializers.FloatField()
    profit = serializers.FloatField()
    publication_year = serializers.IntegerField(min_value=1900)

    def validate_siret_number(self, value):
        return validate_digits(value, SIRET_LENGTH, 'SIRET')


class AuditSaveSerializer(serializers.Serializer):
    """Body de l'enregistrement d'un audit : entreprise, dirigeant (facultatif) et audit."""

    company = CompanySaveSerializer()
    ceo = CeoSaveSerializer(required=False)
    audit = AuditFieldsSerializer()

    def validate(self, data):
        company = data['company']
        if not data['audit']['siret_number'].startswith(company['siren_number']):
            raise serializers.ValidationError({'audit': {'siret_number': "Ce SIRET n'appartient pas à cette entreprise."}})
        if not Company.objects.filter(siren_number=company['siren_number']).exists():
            # Nouvelle entreprise : toutes ses colonnes sont obligatoires, dirigeant compris.
            required = ['company_name', 'naf_code', 'industry', 'city', 'company_type']
            missing = {field: 'Obligatoire pour une nouvelle entreprise.' for field in required if field not in company}
            if missing:
                raise serializers.ValidationError({'company': missing})
            if 'ceo' not in data:
                raise serializers.ValidationError({'ceo': 'Obligatoire pour une nouvelle entreprise.'})
        return data


class DocumentUploadSerializer(serializers.Serializer):
    """
    Body (multipart/form-data) de l'upload de documents : les fichiers (champ `files`
    répété une fois par fichier). L'audit est donné par l'URL.
    """

    files = serializers.ListField(
        child=serializers.FileField(max_length=255, allow_empty_file=False),
        allow_empty=False,
    )


def validate_answer(answer_type: str, value, choices: list[str]):
    """
    Réponse du dirigeant vérifiée selon le type de la question, au format enregistré dans
    `Question.answer` : nombre pour montant, pourcentage et nombre ; "AAAA-MM-JJ" pour date ;
    booléen pour oui_non ; une des options pour choix ; texte non vide sinon.
    """
    if answer_type in (TypeReponse.MONTANT, TypeReponse.POURCENTAGE, TypeReponse.NOMBRE):
        # bool est un int en Python : true ne doit pas passer pour 1.
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise serializers.ValidationError({'answer': 'Un nombre est attendu (ex. 340000.50).'})
        return value
    if answer_type == TypeReponse.DATE:
        try:
            if not isinstance(value, str) or not ISO_DATE.fullmatch(value):
                raise ValueError
            return date.fromisoformat(value).isoformat()
        except ValueError:
            raise serializers.ValidationError({'answer': 'Une date au format AAAA-MM-JJ est attendue.'}) from None
    if answer_type == TypeReponse.OUI_NON:
        if not isinstance(value, bool):
            raise serializers.ValidationError({'answer': 'true ou false est attendu.'})
        return value
    if answer_type == TypeReponse.CHOIX:
        if value not in choices:
            raise serializers.ValidationError({'answer': f"Une des options est attendue : {', '.join(choices)}."})
        return value
    if not isinstance(value, str) or not value.strip():
        raise serializers.ValidationError({'answer': 'Un texte non vide est attendu.'})
    if len(value) > MAX_TEXT_ANSWER_LENGTH:
        raise serializers.ValidationError({'answer': f'{MAX_TEXT_ANSWER_LENGTH} caractères au maximum.'})
    return value.strip()


class QuestionAnswerSerializer(serializers.Serializer):
    """
    Body de la réponse à une question du questionnaire adaptatif. La question (son type et ses
    options) est passée dans le contexte : {'question': question}.
    - status = repondue : `answer` obligatoire, du type de la question ;
    - status = ignoree ou en_attente : pas de `answer` (la réponse enregistrée est effacée).
    """

    status = serializers.ChoiceField(choices=StatutQuestion.choices)
    answer = serializers.JSONField(required=False, allow_null=True)

    def validate(self, data):
        question = self.context['question']
        answer = data.get('answer')
        if data['status'] != StatutQuestion.REPONDUE:
            if answer is not None:
                raise serializers.ValidationError(
                    {'answer': 'Pas de réponse pour une question ignorée ou remise en attente.'}
                )
            return data
        if answer is None:
            raise serializers.ValidationError({'answer': 'Obligatoire pour une question répondue.'})
        choices = json.loads(question.choices) if question.choices else []
        data['answer'] = validate_answer(question.answer_type, answer, choices)
        return data
