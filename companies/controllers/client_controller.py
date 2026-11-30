from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..services.clients import list_clients


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_clients(request):
    """
    Liste des clients (« Portefeuille ») : secteur, dirigeant, nombre d'audits et date du dernier
    audit, triée par dernier audit décroissant. Sans paramètre : la recherche se fait côté front.
    """
    return Response(list_clients(), status=status.HTTP_200_OK)
