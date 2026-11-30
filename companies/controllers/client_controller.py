from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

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
