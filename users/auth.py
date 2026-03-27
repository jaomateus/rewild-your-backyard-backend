from django.db import connection


def get_user_id_from_token(token):
    """Look up a Better Auth session token directly in the shared DB."""
    # Better Auth cookie format: "<token>.<signature>" — strip the signature
    token = token.split(".")[0]
    with connection.cursor() as cursor:
        cursor.execute(
            'SELECT "userId" FROM session WHERE token = %s AND "expiresAt" > NOW()',
            [token],
        )
        row = cursor.fetchone()
    return row[0] if row else None


def get_user_id_from_request(request):
    """Extract Better Auth user ID from request cookies or Authorization header."""
    token = request.COOKIES.get("better-auth.session_token")
    if not token:
        auth_header = request.META.get("HTTP_AUTHORIZATION", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]

    if not token:
        return None

    return get_user_id_from_token(token)
