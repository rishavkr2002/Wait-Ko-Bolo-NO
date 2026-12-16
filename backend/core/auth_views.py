"""Authentication API views for Wait Ko Bolo NO (WKBN)."""

import logging

from django.contrib.auth import get_user_model, logout
from django.db.models import Q
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .auth_serializers import LoginSerializer, RegisterSerializer, serialize_user
from .models import Organization
from .notifications import mask_email
from .querysets import annotate_organization_queryset
from .serializers import OrganizationSerializer
from .throttles import AuthLoginRateThrottle, AuthRegisterRateThrottle

logger = logging.getLogger('core.auth')

User = get_user_model()


def _user_auth_payload(user, request=None, token: Token | None = None) -> dict:
    organizations = (
        annotate_organization_queryset(
            Organization.objects.filter(
                Q(owner=user)
                | Q(staff_members__user=user, staff_members__is_active=True)
            )
            .distinct()
            .order_by('name', 'id')
        )
    )
    context = {'request': request} if request is not None else {}
    payload = {
        'user': serialize_user(user),
        'organizations': OrganizationSerializer(
            organizations, many=True, context=context
        ).data,
    }
    if token is not None:
        payload['token'] = token.key
    return payload


class RegisterView(APIView):
    """Register a new WKBN user and create their initial organization."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthRegisterRateThrottle]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token, _ = Token.objects.get_or_create(user=user)
        logger.info('New account registered user_id=%s email=%s', user.id, mask_email(user.email))
        return Response(
            _user_auth_payload(user, request=request, token=token),
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticate an existing WKBN user via email and password."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthLoginRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email'].strip().lower()
        password = serializer.validated_data['password']

        user = User.objects.filter(
            Q(email__iexact=email) | Q(username__iexact=email)
        ).first()

        if user is None or not user.check_password(password) or not user.is_active:
            logger.warning('Failed login attempt for %s', mask_email(email))
            return Response(
                {'detail': 'Invalid email or password.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        token, _ = Token.objects.get_or_create(user=user)
        logger.info('Successful login user_id=%s', user.id)
        return Response(
            _user_auth_payload(user, request=request, token=token),
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """Revoke the current user's API token and end any active session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user_id = request.user.id
        if isinstance(request.auth, Token):
            Token.objects.filter(pk=request.auth.pk).delete()
        else:
            Token.objects.filter(user=request.user).delete()
        logout(request)
        logger.info('User logged out user_id=%s', user_id)
        return Response(
            {'detail': 'Logged out successfully.'},
            status=status.HTTP_200_OK,
        )


class CurrentUserView(APIView):
    """Return the authenticated user's profile and accessible organizations."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            _user_auth_payload(request.user, request=request),
            status=status.HTTP_200_OK,
        )
