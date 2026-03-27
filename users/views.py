from graphene_django.views import GraphQLView
from users.auth import get_user_id_from_request


class AuthGraphQLView(GraphQLView):
    def get_context(self, request):
        context = request
        context.user_id = get_user_id_from_request(request)
        return context
