from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import Company
from ..serializers import CeoContactUpdateSerializer
from ..services.clients import get_client, list_clients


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
