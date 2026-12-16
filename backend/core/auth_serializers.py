"""Authentication serializers for Wait Ko Bolo NO (WKBN)."""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import Q
from rest_framework import serializers

from .models import Organization, StaffMember, UserProfile

User = get_user_model()


def serialize_user(user) -> dict:
    """Return safe, non-sensitive user account details."""
    profile = getattr(user, 'profile', None)
    full_name = (
        profile.full_name
        if profile and profile.full_name
        else user.get_full_name() or user.email or user.username
    )
    return {
        'id': user.id,
        'email': user.email,
        'full_name': full_name,
        'date_joined': user.date_joined.isoformat(),
    }


class RegisterSerializer(serializers.Serializer):
    """Validate and create a new user account with an owned organization."""

    full_name = serializers.CharField(
        max_length=150,
        required=False,
        allow_blank=True,
        default='',
        trim_whitespace=True,
    )
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    organization_name = serializers.CharField(
        max_length=120,
        required=False,
        allow_blank=True,
        default='',
        trim_whitespace=True,
    )
    organization_category = serializers.CharField(
        max_length=80,
        required=False,
        allow_blank=True,
        default='General Service',
        trim_whitespace=True,
    )

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(
            Q(email__iexact=normalized) | Q(username__iexact=normalized)
        ).exists():
            raise serializers.ValidationError(
                'An account with this email address already exists.'
            )
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def create(self, validated_data: dict):
        email = validated_data['email']
        full_name = validated_data.get('full_name', '').strip()
        password = validated_data['password']
        org_name = validated_data.get('organization_name', '').strip()
        org_category = (
            validated_data.get('organization_category', '').strip()
            or 'General Service'
        )

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=full_name[:150],
            )
            UserProfile.objects.create(
                user=user,
                full_name=full_name,
            )
            # Link any pending staff invitations matching this email
            StaffMember.objects.filter(
                email__iexact=email,
                user__isnull=True,
            ).update(user=user)

            resolved_org_name = (
                org_name
                or (f"{full_name}'s Organization" if full_name else 'My Organization')
            )
            Organization.objects.create(
                owner=user,
                name=resolved_org_name,
                category=org_category,
            )

        return user


class LoginSerializer(serializers.Serializer):
    """Validate email and password credentials."""

    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True)
