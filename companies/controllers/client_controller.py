from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import Company
from ..serializers import CeoContactUpdateSerializer
from ..services.clients import (
    InseeUnavailableError, SirenNotFoundError, get_client, list_clients, refresh_client,
)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_clients(request):
    """
    Liste des clients (« Portefeuille ») : secteur, dirigeant, nombre d'audits et date du dernier
    audit, triée par dernier audit décroissant. Sans paramètre : la recherche se fait côté front.
    """
    return Response(list_clients(), status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_client_detail(request, pk):
    """
    Fiche client : identité (secteur, catégorie juridique, commune, dirigeant) et historique des
    audits, du plus récent au plus ancien, avec statut, étape, perte annuelle et score de santé
    calculés comme sur le tableau de bord (valent null si le secteur n'a pas de moteur de calcul).
    404 si le client n'existe pas.
    """
    client = get_client(pk)
    if client is None:
        return Response({'detail': 'Client introuvable.'}, status=status.HTTP_404_NOT_FOUND)
    return Response(client, status=status.HTTP_200_OK)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def update_client_ceo(request, pk):
    """
    Modifie l'e-mail et/ou le téléphone du dirigeant du client (`company.ceo_info`) et renvoie la
    fiche complète, au même format que `get_client_detail`. Tout autre champ envoyé est ignoré.
    Le dirigeant peut être partagé entre plusieurs entreprises : la modification vaut pour toutes.
    404 si le client n'existe pas ; 400 s'il n'a pas de dirigeant ou si un champ est invalide.
    """
    company = Company.objects.select_related('ceo_info').filter(pk=pk).first()
    if company is None:
        return Response({'detail': 'Client introuvable.'}, status=status.HTTP_404_NOT_FOUND)
    if company.ceo_info_id is None:
        return Response(
            {'detail': "Ce client n'a pas de dirigeant enregistré."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    serializer = CeoContactUpdateSerializer(data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    if serializer.validated_data:
        ceo_info = company.ceo_info
        for field, value in serializer.validated_data.items():
            setattr(ceo_info, field, value)
        ceo_info.save(update_fields=list(serializer.validated_data))
    return Response(get_client(pk), status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def refresh_client_from_insee(request, pk):
    """
    Rafraîchit le client depuis l'INSEE (raison sociale, code NAF, commune, catégorie juridique)
    et renvoie {client: fiche complète, modifications: [{champ, avant, apres}]}.
    Ne touche ni au secteur Alumny, ni au dirigeant, ni aux chiffres des audits.
    404 si le client n'existe pas ou si l'INSEE ne connaît pas son SIREN ; 502 si l'INSEE ne répond pas.
    """
    company = Company.objects.select_related('city', 'company_type').filter(pk=pk).first()
    if company is None:
        return Response({'detail': 'Client introuvable.'}, status=status.HTTP_404_NOT_FOUND)
    try:
        changes = refresh_client(company)
    except SirenNotFoundError:
        return Response({'detail': "SIREN introuvable à l'INSEE."}, status=status.HTTP_404_NOT_FOUND)
    except InseeUnavailableError:
        return Response(
            {'detail': 'INSEE injoignable, réessayez plus tard.'},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    return Response({'client': get_client(pk), 'modifications': changes}, status=status.HTTP_200_OK)
