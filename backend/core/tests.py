"""API tests for Wait Ko Bolo NO (WKBN) authentication, ownership, and queues."""

import io
import json
import os
import smtplib
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connections, transaction
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from .models import (
    CustomerNotificationPreference,
    InAppNotification,
    NotificationEvent,
    Organization,
    OrganizationNotificationSettings,
    Queue,
    QueueToken,
    ServiceCounter,
    StaffMember,
    TokenHistory,
)
from .notifications import notification_service

User = get_user_model()


class AuthenticationAndOwnershipTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.register_url = reverse('auth-register')
        self.login_url = reverse('auth-login')
        self.logout_url = reverse('auth-logout')
        self.me_url = reverse('auth-me')
        self.org_list_url = reverse('organization-list-create')
        self.queue_list_url = reverse('queue-list-create')

    def _register_user(
        self,
        email: str,
        password: str = 'StrongPass123!',
        full_name: str = 'Test Owner',
        org_name: str = 'Owner Clinic',
    ):
        return self.client.post(
            self.register_url,
            {
                'full_name': full_name,
                'email': email,
                'password': password,
                'organization_name': org_name,
            },
            format='json',
        )

    def test_successful_registration(self):
        response = self._register_user('owner@wkbn.test', org_name='Apollo Desk')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['user']['email'], 'owner@wkbn.test')
        self.assertEqual(response.data['user']['full_name'], 'Test Owner')
        self.assertNotIn('password', response.data['user'])
        self.assertEqual(len(response.data['organizations']), 1)
        self.assertEqual(response.data['organizations'][0]['name'], 'Apollo Desk')

        user = User.objects.get(email='owner@wkbn.test')
        self.assertNotEqual(user.password, 'StrongPass123!')
        self.assertTrue(user.check_password('StrongPass123!'))

    def test_duplicate_email_rejection(self):
        first = self._register_user('dup@wkbn.test')
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        second = self._register_user('DUP@wkbn.test')
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', second.data)

    def test_successful_login(self):
        self._register_user('login@wkbn.test', password='MyValidPassword99!')
        response = self.client.post(
            self.login_url,
            {'email': 'LOGIN@wkbn.test', 'password': 'MyValidPassword99!'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['user']['email'], 'login@wkbn.test')

    def test_incorrect_password_rejection(self):
        self._register_user('wrongpass@wkbn.test', password='CorrectPassword99!')
        response = self.client.post(
            self.login_url,
            {'email': 'wrongpass@wkbn.test', 'password': 'WrongPassword!'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn('token', response.data)

    def test_logout_invalidates_token(self):
        reg = self._register_user('logout@wkbn.test')
        token = reg.data['token']

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')
        me_before = self.client.get(self.me_url)
        self.assertEqual(me_before.status_code, status.HTTP_200_OK)

        logout_res = self.client.post(self.logout_url)
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)
        self.assertFalse(Token.objects.filter(key=token).exists())

        me_after = self.client.get(self.me_url)
        self.assertEqual(me_after.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unauthorized_access_rejection(self):
        owner = User.objects.create_user(
            username='private@wkbn.test',
            email='private@wkbn.test',
            password='StrongPassword123!',
        )
        org = Organization.objects.create(owner=owner, name='Private Org')
        queue = Queue.objects.create(organization=org, name='Private Queue')

        protected_gets = [
            self.me_url,
            self.org_list_url,
            reverse('organization-detail', kwargs={'pk': org.pk}),
            self.queue_list_url,
            reverse('queue-detail', kwargs={'pk': queue.pk}),
        ]
        for url in protected_gets:
            self.assertEqual(
                self.client.get(url).status_code,
                status.HTTP_401_UNAUTHORIZED,
            )

        self.assertEqual(
            self.client.post(
                self.queue_list_url,
                {'name': 'Blocked Queue'},
                format='json',
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.post(
                reverse('queue-call-next', kwargs={'pk': queue.pk})
            ).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_authorized_access_and_organization_ownership(self):
        user_a = self._register_user('usera@wkbn.test', org_name='Org A').data
        user_b = self._register_user('userb@wkbn.test', org_name='Org B').data
        org_b_id = user_b['organizations'][0]['id']

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {user_a['token']}")
        orgs_res = self.client.get(self.org_list_url)
        self.assertEqual(orgs_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(orgs_res.data), 1)
        self.assertEqual(orgs_res.data[0]['name'], 'Org A')

        forbidden_org_detail = self.client.get(
            reverse('organization-detail', kwargs={'pk': org_b_id})
        )
        self.assertEqual(forbidden_org_detail.status_code, status.HTTP_403_FORBIDDEN)

    def test_queue_access_restrictions(self):
        user_a = self._register_user('qa@wkbn.test', org_name='Clinic A').data
        user_b = self._register_user('qb@wkbn.test', org_name='Clinic B').data
        org_b_id = user_b['organizations'][0]['id']

        # User B creates a queue in Clinic B
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {user_b['token']}")
        b_queue_res = self.client.post(
            self.queue_list_url,
            {'name': 'Billing B', 'code_prefix': 'BB', 'organization': org_b_id},
            format='json',
        )
        self.assertEqual(b_queue_res.status_code, status.HTTP_201_CREATED)
        b_queue_id = b_queue_res.data['id']

        # User A creates a queue in Clinic A
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {user_a['token']}")
        a_queue_res = self.client.post(
            self.queue_list_url,
            {'name': 'Reception A', 'code_prefix': 'RA'},
            format='json',
        )
        self.assertEqual(a_queue_res.status_code, status.HTTP_201_CREATED)

        # User A only sees Clinic A queues
        a_list = self.client.get(self.queue_list_url)
        self.assertEqual(a_list.status_code, status.HTTP_200_OK)
        self.assertEqual(len(a_list.data), 1)
        self.assertEqual(a_list.data[0]['name'], 'Reception A')

        # User A cannot create a queue in Clinic B
        cross_create = self.client.post(
            self.queue_list_url,
            {'name': 'Injected', 'organization': org_b_id},
            format='json',
        )
        self.assertEqual(cross_create.status_code, status.HTTP_403_FORBIDDEN)

        # User A cannot view Clinic B queue detail or advance Clinic B queue
        self.assertEqual(
            self.client.get(
                reverse('queue-detail', kwargs={'pk': b_queue_id})
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.post(
                reverse('queue-call-next', kwargs={'pk': b_queue_id})
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )


class FoundationAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username='clinic@wkbn.test',
            email='clinic@wkbn.test',
            password='ClinicPassword123!',
        )
        self.token, _ = Token.objects.get_or_create(user=self.owner)
        self.org = Organization.objects.create(
            owner=self.owner,
            name='City Care Clinic',
            category='Healthcare',
            description='Outpatient consultation desk',
        )
        self.queue = Queue.objects.create(
            organization=self.org,
            name='General Consultation',
            code_prefix='GCC',
            avg_service_minutes=5,
        )

    def test_health_endpoint(self):
        response = self.client.get(reverse('api-health'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'ok')
        self.assertEqual(response.data['short_name'], 'WKBN')
        self.assertEqual(response.data['database'], 'ok')
        self.assertIn('active_queues_count', response.data)

    def test_join_queue_and_track_token(self):
        join_url = reverse('queue-join', kwargs={'pk': self.queue.pk})
        first = self.client.post(
            join_url,
            {'customer_name': 'Aarav', 'customer_phone': '9999999999'},
            format='json',
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(first.data['token_code'], 'GCC-001')
        self.assertEqual(first.data['tracking']['position_ahead'], 0)

        second = self.client.post(
            join_url,
            {'customer_name': 'Diya'},
            format='json',
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.data['token_code'], 'GCC-002')
        self.assertEqual(second.data['tracking']['position_ahead'], 1)
        self.assertEqual(second.data['tracking']['estimated_wait_minutes'], 5)

        track = self.client.get(
            reverse('token-tracking', kwargs={'identifier': 'GCC-002'})
        )
        self.assertEqual(track.status_code, status.HTTP_200_OK)
        self.assertEqual(track.data['customer_name'], 'Diya')

    def test_call_next_advances_queue(self):
        join_url = reverse('queue-join', kwargs={'pk': self.queue.pk})
        self.client.post(join_url, {'customer_name': 'Aarav'}, format='json')
        self.client.post(join_url, {'customer_name': 'Diya'}, format='json')

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        call_next_url = reverse('queue-call-next', kwargs={'pk': self.queue.pk})
        first_call = self.client.post(call_next_url)
        self.assertEqual(first_call.status_code, status.HTTP_200_OK)
        self.assertEqual(first_call.data['serving_token']['token_code'], 'GCC-001')

        second_call = self.client.post(call_next_url)
        self.assertEqual(second_call.status_code, status.HTTP_200_OK)
        self.assertEqual(second_call.data['completed_token'], 'GCC-001')
        self.assertEqual(second_call.data['serving_token']['token_code'], 'GCC-002')

        t1 = QueueToken.objects.get(queue=self.queue, token_number=1)
        t2 = QueueToken.objects.get(queue=self.queue, token_number=2)
        self.assertEqual(t1.status, QueueToken.Status.COMPLETED)
        self.assertEqual(t2.status, QueueToken.Status.SERVING)

    def test_paused_queue_rejects_join(self):
        self.queue.status = Queue.Status.PAUSED
        self.queue.save()
        join_url = reverse('queue-join', kwargs={'pk': self.queue.pk})
        response = self.client.post(join_url, {'customer_name': 'Rohan'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class OrganizationManagementTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.register_url = reverse('auth-register')
        self.org_list_url = reverse('organization-list-create')
        self.queue_list_url = reverse('queue-list-create')

        user_a_res = self.client.post(
            self.register_url,
            {
                'full_name': 'Owner A',
                'email': 'orga@wkbn.test',
                'password': 'StrongPassword123!',
                'organization_name': 'Primary Clinic',
            },
            format='json',
        ).data
        self.token_a = user_a_res['token']
        self.org_a_id = user_a_res['organizations'][0]['id']

        user_b_res = self.client.post(
            self.register_url,
            {
                'full_name': 'Owner B',
                'email': 'orgb@wkbn.test',
                'password': 'StrongPassword123!',
                'organization_name': 'Competitor Lab',
            },
            format='json',
        ).data
        self.token_b = user_b_res['token']
        self.org_b_id = user_b_res['organizations'][0]['id']

    def test_create_organization_with_full_profile(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        payload = {
            'name': 'Metro Dental Studio',
            'category': 'Healthcare',
            'description': 'Appointments and walk-in dental triage.',
            'email': 'desk@metrodental.test',
            'phone': '+91 98765 43210',
            'address': '42 MG Road, Bengaluru',
            'logo': 'https://example.com/logo.png',
            'default_avg_service_minutes': 12,
            'accepting_walkins': True,
        }
        response = self.client.post(self.org_list_url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['name'], 'Metro Dental Studio')
        self.assertEqual(response.data['email'], 'desk@metrodental.test')
        self.assertEqual(response.data['phone'], '+91 98765 43210')
        self.assertEqual(response.data['address'], '42 MG Road, Bengaluru')
        self.assertEqual(response.data['logo'], 'https://example.com/logo.png')
        self.assertEqual(response.data['default_avg_service_minutes'], 12)
        self.assertTrue(response.data['slug'].startswith('metro-dental-studio'))

        list_res = self.client.get(self.org_list_url)
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_res.data), 2)

    def test_organization_validation_rejects_invalid_inputs(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        bad_payload = {
            'name': 'A',
            'email': 'not-an-email',
            'phone': 'abc',
            'logo': 'not-a-url',
            'default_avg_service_minutes': 0,
        }
        response = self.client.post(self.org_list_url, bad_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        for field in ('name', 'email', 'phone', 'logo', 'default_avg_service_minutes'):
            self.assertIn(field, response.data)

    def test_retrieve_and_update_organization_profile_and_settings(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        detail_url = reverse('organization-detail', kwargs={'pk': self.org_a_id})

        get_res = self.client.get(detail_url)
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertEqual(get_res.data['name'], 'Primary Clinic')

        patch_res = self.client.patch(
            detail_url,
            {
                'name': 'Primary Care Hub',
                'description': 'Updated multi-counter outpatient center.',
                'email': 'care@primaryhub.test',
                'phone': '+91 91234 56789',
                'address': '10 Park Street, Kolkata',
                'accepting_walkins': False,
                'default_avg_service_minutes': 8,
            },
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['name'], 'Primary Care Hub')
        self.assertEqual(patch_res.data['email'], 'care@primaryhub.test')
        self.assertFalse(patch_res.data['accepting_walkins'])
        self.assertEqual(patch_res.data['default_avg_service_minutes'], 8)

        # Verify queue creation respects disabled walk-ins setting on join
        queue_res = self.client.post(
            self.queue_list_url,
            {'name': 'Triage', 'organization': self.org_a_id},
            format='json',
        )
        self.assertEqual(queue_res.status_code, status.HTTP_201_CREATED)
        join_res = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_res.data['id']}),
            {'customer_name': 'Visitor'},
            format='json',
        )
        self.assertEqual(join_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unauthorized_organization_access_rejected(self):
        detail_b = reverse('organization-detail', kwargs={'pk': self.org_b_id})

        # Unauthenticated
        self.client.credentials()
        self.assertEqual(self.client.get(detail_b).status_code, status.HTTP_401_UNAUTHORIZED)

        # Wrong owner (Owner A accessing Owner B's organization)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        self.assertEqual(self.client.get(detail_b).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.patch(detail_b, {'name': 'Hacked'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.client.delete(detail_b).status_code, status.HTTP_403_FORBIDDEN)

        # Owner A filtering queues by Owner B's organization ID
        self.assertEqual(
            self.client.get(f'{self.queue_list_url}?organization={self.org_b_id}').status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_cross_organization_queue_isolation_for_same_owner(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        org2_res = self.client.post(
            self.org_list_url,
            {'name': 'Branch Two', 'category': 'Banking & Finance'},
            format='json',
        )
        self.assertEqual(org2_res.status_code, status.HTTP_201_CREATED)
        org2_id = org2_res.data['id']

        self.client.post(
            self.queue_list_url,
            {'name': 'Primary Queue', 'organization': self.org_a_id},
            format='json',
        )
        self.client.post(
            self.queue_list_url,
            {'name': 'Branch Queue', 'organization': org2_id},
            format='json',
        )

        org1_queues = self.client.get(f'{self.queue_list_url}?organization={self.org_a_id}')
        org2_queues = self.client.get(f'{self.queue_list_url}?organization={org2_id}')
        self.assertEqual(len(org1_queues.data), 1)
        self.assertEqual(org1_queues.data[0]['name'], 'Primary Queue')
        self.assertEqual(len(org2_queues.data), 1)
        self.assertEqual(org2_queues.data[0]['name'], 'Branch Queue')

    def test_upload_organization_logo_file_and_reject_invalid_extension(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        detail_url = reverse('organization-detail', kwargs={'pk': self.org_a_id})

        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir):
                svg_bytes = (
                    b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32">'
                    b'<rect width="32" height="32" fill="#3b82f6"/></svg>'
                )
                logo_upload = SimpleUploadedFile(
                    'clinic-logo.svg',
                    svg_bytes,
                    content_type='image/svg+xml',
                )
                patch_res = self.client.patch(
                    detail_url,
                    {'logo_file': logo_upload},
                    format='multipart',
                )
                self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
                self.assertIn('/media/organization_logos/', patch_res.data['logo_display_url'])
                self.assertTrue(patch_res.data['is_active'])
                self.assertTrue(patch_res.data['accepting_walkins'])

                create_res = self.client.post(
                    self.org_list_url,
                    {'name': 'Multipart Clinic', 'logo_file': SimpleUploadedFile('m.svg', svg_bytes, content_type='image/svg+xml')},
                    format='multipart',
                )
                self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
                self.assertTrue(create_res.data['is_active'])
                self.assertTrue(create_res.data['accepting_walkins'])

                invalid_file = SimpleUploadedFile(
                    'script.txt',
                    b'not an image',
                    content_type='text/plain',
                )
                bad_res = self.client.patch(
                    detail_url,
                    {'logo_file': invalid_file},
                    format='multipart',
                )
                self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn('logo_file', bad_res.data)


class AdvancedQueueManagementTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.register_url = reverse('auth-register')
        self.login_url = reverse('auth-login')
        self.counter_list_url = reverse('counter-list-create')
        self.staff_list_url = reverse('staff-list-create')
        self.queue_list_url = reverse('queue-list-create')

        owner_a_res = self.client.post(
            self.register_url,
            {
                'full_name': 'Owner Alpha',
                'email': 'step5a@wkbn.test',
                'password': 'StrongPassword123!',
                'organization_name': 'Alpha Medical',
            },
            format='json',
        ).data
        self.token_a = owner_a_res['token']
        self.org_a_id = owner_a_res['organizations'][0]['id']

        owner_b_res = self.client.post(
            self.register_url,
            {
                'full_name': 'Owner Beta',
                'email': 'step5b@wkbn.test',
                'password': 'StrongPassword123!',
                'organization_name': 'Beta Services',
            },
            format='json',
        ).data
        self.token_b = owner_b_res['token']
        self.org_b_id = owner_b_res['organizations'][0]['id']

    def test_counter_crud_and_safe_deletion(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        create_res = self.client.post(
            self.counter_list_url,
            {
                'organization': self.org_a_id,
                'name': 'Counter 1',
                'description': 'Primary triage desk',
                'is_active': True,
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        counter_id = create_res.data['id']

        edit_res = self.client.patch(
            reverse('counter-detail', kwargs={'pk': counter_id}),
            {'name': 'Counter 1A', 'is_active': False},
            format='json',
        )
        self.assertEqual(edit_res.status_code, status.HTTP_200_OK)
        self.assertEqual(edit_res.data['name'], 'Counter 1A')
        self.assertFalse(edit_res.data['is_active'])

        # Reactivate and attach a queue with an active waiting token
        self.client.patch(
            reverse('counter-detail', kwargs={'pk': counter_id}),
            {'is_active': True},
            format='json',
        )
        queue_res = self.client.post(
            self.queue_list_url,
            {
                'organization': self.org_a_id,
                'counter': counter_id,
                'name': 'Triage Queue',
                'code_prefix': 'TRG',
            },
            format='json',
        )
        queue_id = queue_res.data['id']

        join_res = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_id}),
            {'customer_name': 'Patient One'},
            format='json',
        )
        token_id = join_res.data['id']

        # Safe deletion blocked while active token exists
        blocked_del = self.client.delete(
            reverse('counter-detail', kwargs={'pk': counter_id})
        )
        self.assertEqual(blocked_del.status_code, status.HTTP_400_BAD_REQUEST)

        # Call & complete the token, then counter deletion succeeds
        self.client.post(reverse('queue-call-next', kwargs={'pk': queue_id}))
        self.client.post(reverse('token-complete', kwargs={'pk': token_id}))
        allowed_del = self.client.delete(
            reverse('counter-detail', kwargs={'pk': counter_id})
        )
        self.assertEqual(allowed_del.status_code, status.HTTP_204_NO_CONTENT)

    def test_counter_cross_organization_access_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_b}')
        counter_b = self.client.post(
            self.counter_list_url,
            {'organization': self.org_b_id, 'name': 'Beta Counter'},
            format='json',
        ).data
        counter_b_id = counter_b['id']

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        self.assertEqual(
            self.client.post(
                self.counter_list_url,
                {'organization': self.org_b_id, 'name': 'Intruder Counter'},
                format='json',
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(
                f'{self.counter_list_url}?organization={self.org_b_id}'
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                reverse('counter-detail', kwargs={'pk': counter_b_id}),
                {'name': 'Hijacked'},
                format='json',
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_queue_configuration_pause_resume_and_capacity(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        queue_res = self.client.post(
            self.queue_list_url,
            {
                'organization': self.org_a_id,
                'name': 'Express Billing',
                'code_prefix': 'EXP',
                'max_capacity': 2,
                'avg_service_minutes': 6,
            },
            format='json',
        )
        self.assertEqual(queue_res.status_code, status.HTTP_201_CREATED)
        queue_id = queue_res.data['id']

        # Reconfigure queue name & prefix
        patch_res = self.client.patch(
            reverse('queue-detail', kwargs={'pk': queue_id}),
            {'name': 'VIP Billing', 'code_prefix': 'VIP', 'avg_service_minutes': 4},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['code_prefix'], 'VIP')

        # Pause blocks joining
        pause_res = self.client.post(
            reverse('queue-pause', kwargs={'pk': queue_id})
        )
        self.assertEqual(pause_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pause_res.data['status'], 'PAUSED')

        paused_join = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_id}),
            {'customer_name': 'Blocked User'},
            format='json',
        )
        self.assertEqual(paused_join.status_code, status.HTTP_400_BAD_REQUEST)

        # Resume enables joining up to max_capacity=2
        resume_res = self.client.post(
            reverse('queue-resume', kwargs={'pk': queue_id})
        )
        self.assertEqual(resume_res.status_code, status.HTTP_200_OK)
        self.assertEqual(resume_res.data['status'], 'OPEN')

        t1 = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_id}),
            {'customer_name': 'Guest 1'},
            format='json',
        )
        t2 = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_id}),
            {'customer_name': 'Guest 2'},
            format='json',
        )
        self.assertEqual(t1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(t1.data['token_code'], 'VIP-001')
        self.assertEqual(t2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(t2.data['token_code'], 'VIP-002')

        # 3rd waiting token exceeds max_capacity=2
        t3_rejected = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_id}),
            {'customer_name': 'Guest 3'},
            format='json',
        )
        self.assertEqual(t3_rejected.status_code, status.HTTP_400_BAD_REQUEST)

        # Calling next frees a waiting slot
        self.client.post(reverse('queue-call-next', kwargs={'pk': queue_id}))
        t3_accepted = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_id}),
            {'customer_name': 'Guest 3'},
            format='json',
        )
        self.assertEqual(t3_accepted.status_code, status.HTTP_201_CREATED)
        self.assertEqual(t3_accepted.data['token_code'], 'VIP-003')

        # Deactivating queue blocks new joins
        self.client.patch(
            reverse('queue-detail', kwargs={'pk': queue_id}),
            {'is_active': False},
            format='json',
        )
        inactive_join = self.client.post(
            reverse('queue-join', kwargs={'pk': queue_id}),
            {'customer_name': 'Guest 4'},
            format='json',
        )
        self.assertEqual(inactive_join.status_code, status.HTTP_400_BAD_REQUEST)

    def test_token_lifecycle_skip_recall_complete_and_invalid_transitions(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        queue_id = self.client.post(
            self.queue_list_url,
            {
                'organization': self.org_a_id,
                'name': 'OPD Desk',
                'code_prefix': 'OPD',
                'avg_service_minutes': 5,
            },
            format='json',
        ).data['id']

        join_url = reverse('queue-join', kwargs={'pk': queue_id})
        t1 = self.client.post(
            join_url,
            {'customer_name': 'Alice', 'customer_phone': '9876543210'},
            format='json',
        ).data
        t2 = self.client.post(join_url, {'customer_name': 'Bob'}, format='json').data
        t3 = self.client.post(join_url, {'customer_name': 'Cara'}, format='json').data

        # Initial ETA for Cara: 2 ahead (Alice, Bob) * 5m = 10m
        self.assertEqual(t3['tracking']['position_ahead'], 2)
        self.assertEqual(t3['tracking']['estimated_wait_minutes'], 10)
        self.assertTrue(t3['tracking']['is_estimate_approximate'])

        # Cannot complete a WAITING token
        bad_complete = self.client.post(
            reverse('token-complete', kwargs={'pk': t1['id']})
        )
        self.assertEqual(bad_complete.status_code, status.HTTP_400_BAD_REQUEST)

        # Call Alice (OPD-001 -> SERVING)
        call_1 = self.client.post(reverse('queue-call-next', kwargs={'pk': queue_id}))
        self.assertEqual(call_1.data['serving_token']['token_code'], 'OPD-001')

        # Skip Alice (SERVING -> SKIPPED)
        skip_1 = self.client.post(reverse('token-skip', kwargs={'pk': t1['id']}))
        self.assertEqual(skip_1.status_code, status.HTTP_200_OK)
        self.assertEqual(skip_1.data['token']['status'], 'SKIPPED')
        self.assertIsNotNone(skip_1.data['token']['skipped_at'])

        # Cara's ETA updates after Alice skipped (only Bob ahead = 1 * 5m = 5m)
        cara_track = self.client.get(
            reverse('token-tracking', kwargs={'identifier': t3['token_code']})
        )
        self.assertEqual(cara_track.data['tracking']['position_ahead'], 1)
        self.assertEqual(cara_track.data['tracking']['estimated_wait_minutes'], 5)

        # Cannot skip an already SKIPPED token
        dup_skip = self.client.post(reverse('token-skip', kwargs={'pk': t1['id']}))
        self.assertEqual(dup_skip.status_code, status.HTTP_400_BAD_REQUEST)

        # Recall Alice while nobody is SERVING -> SERVING again with called_count=2
        recall_1 = self.client.post(reverse('token-recall', kwargs={'pk': t1['id']}))
        self.assertEqual(recall_1.status_code, status.HTTP_200_OK)
        self.assertEqual(recall_1.data['token']['status'], 'SERVING')
        self.assertEqual(recall_1.data['token']['called_count'], 2)
        self.assertIsNotNone(recall_1.data['token']['recalled_at'])

        # Call Bob while Alice is serving -> Bob becomes SERVING and Alice COMPLETED
        # First skip Bob's upcoming turn or complete Alice directly
        complete_1 = self.client.post(
            reverse('token-complete', kwargs={'pk': t1['id']})
        )
        self.assertEqual(complete_1.status_code, status.HTTP_200_OK)
        self.assertEqual(complete_1.data['token']['status'], 'COMPLETED')

        # Cannot recall a COMPLETED token
        bad_recall = self.client.post(reverse('token-recall', kwargs={'pk': t1['id']}))
        self.assertEqual(bad_recall.status_code, status.HTTP_400_BAD_REQUEST)

        # Call Bob (SERVING), skip Cara, verify recalling Cara while Bob is SERVING is blocked
        self.client.post(reverse('queue-call-next', kwargs={'pk': queue_id}))
        self.client.post(reverse('token-skip', kwargs={'pk': t3['id']}))
        blocked_recall = self.client.post(
            reverse('token-recall', kwargs={'pk': t3['id']})
        )
        self.assertEqual(blocked_recall.status_code, status.HTTP_400_BAD_REQUEST)

        # Verify history recorded on Alice (JOINED -> CALLED -> SKIPPED -> RECALLED -> COMPLETED)
        alice_track = self.client.get(
            reverse('token-tracking', kwargs={'identifier': t1['token_code']})
        )
        actions = [h['action'] for h in alice_track.data['history']]
        self.assertEqual(
            actions,
            ['JOINED', 'CALLED', 'SKIPPED', 'RECALLED', 'COMPLETED'],
        )

        # Public tracking strips private customer_phone for unauthenticated clients
        self.client.credentials()
        public_track = self.client.get(
            reverse('token-tracking', kwargs={'identifier': t1['token_code']})
        )
        self.assertEqual(public_track.status_code, status.HTTP_200_OK)
        self.assertNotIn('customer_phone', public_track.data)

    def test_estimated_wait_time_accounts_for_active_counters(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        # Create 2 active counters in Org A
        self.client.post(
            self.counter_list_url,
            {'organization': self.org_a_id, 'name': 'Desk 1', 'is_active': True},
            format='json',
        )
        self.client.post(
            self.counter_list_url,
            {'organization': self.org_a_id, 'name': 'Desk 2', 'is_active': True},
            format='json',
        )
        # Pool queue (counter=None) uses all active org counters (2)
        queue_id = self.client.post(
            self.queue_list_url,
            {
                'organization': self.org_a_id,
                'name': 'Multi-Counter Pool',
                'code_prefix': 'POL',
                'avg_service_minutes': 6,
            },
            format='json',
        ).data['id']

        join_url = reverse('queue-join', kwargs={'pk': queue_id})
        self.client.post(join_url, {'customer_name': 'P1'}, format='json')
        self.client.post(join_url, {'customer_name': 'P2'}, format='json')
        p3 = self.client.post(join_url, {'customer_name': 'P3'}, format='json').data

        # 2 ahead * 6 min / 2 active counters = 6 min
        self.assertEqual(p3['tracking']['active_counters_count'], 2)
        self.assertEqual(p3['tracking']['estimated_wait_minutes'], 6)

    def test_staff_assignment_and_permissions(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        c1 = self.client.post(
            self.counter_list_url,
            {'organization': self.org_a_id, 'name': 'Assigned Counter'},
            format='json',
        ).data
        c2 = self.client.post(
            self.counter_list_url,
            {'organization': self.org_a_id, 'name': 'Restricted Counter'},
            format='json',
        ).data

        q1 = self.client.post(
            self.queue_list_url,
            {
                'organization': self.org_a_id,
                'counter': c1['id'],
                'name': 'Queue One',
                'code_prefix': 'Q1',
            },
            format='json',
        ).data
        q2 = self.client.post(
            self.queue_list_url,
            {
                'organization': self.org_a_id,
                'counter': c2['id'],
                'name': 'Queue Two',
                'code_prefix': 'Q2',
            },
            format='json',
        ).data

        # Owner creates counter staff member assigned ONLY to Counter 1
        staff_res = self.client.post(
            self.staff_list_url,
            {
                'organization': self.org_a_id,
                'full_name': 'Staff Priya',
                'email': 'priya.staff@wkbn.test',
                'password': 'StaffPassword123!',
                'role': 'COUNTER_STAFF',
                'counters': [c1['id']],
            },
            format='json',
        )
        self.assertEqual(staff_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(staff_res.data['has_account'])

        # Owner B cannot see Owner A's staff
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_b}')
        self.assertEqual(
            self.client.get(
                f'{self.staff_list_url}?organization={self.org_a_id}'
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(len(self.client.get(self.staff_list_url).data), 0)

        # Customer joins Queue One & Queue Two
        self.client.credentials()
        self.client.post(
            reverse('queue-join', kwargs={'pk': q1['id']}),
            {'customer_name': 'Walkin 1'},
            format='json',
        )
        self.client.post(
            reverse('queue-join', kwargs={'pk': q2['id']}),
            {'customer_name': 'Walkin 2'},
            format='json',
        )

        # Staff Priya logs in
        login_res = self.client.post(
            self.login_url,
            {'email': 'priya.staff@wkbn.test', 'password': 'StaffPassword123!'},
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        staff_token = login_res.data['token']
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {staff_token}')

        # Priya CAN operate Queue One (assigned counter)
        call_q1 = self.client.post(
            reverse('queue-call-next', kwargs={'pk': q1['id']})
        )
        self.assertEqual(call_q1.status_code, status.HTTP_200_OK)
        self.assertEqual(call_q1.data['serving_token']['token_code'], 'Q1-001')

        # Priya CANNOT operate Queue Two (unassigned counter -> 403)
        call_q2 = self.client.post(
            reverse('queue-call-next', kwargs={'pk': q2['id']})
        )
        self.assertEqual(call_q2.status_code, status.HTTP_403_FORBIDDEN)

        # Priya CANNOT manage staff or create counters or edit org settings
        self.assertEqual(
            self.client.post(
                self.counter_list_url,
                {'organization': self.org_a_id, 'name': 'Unauthorized'},
                format='json',
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.patch(
                reverse('organization-detail', kwargs={'pk': self.org_a_id}),
                {'name': 'Tampered'},
                format='json',
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )


class SimultaneousCallNextTests(TransactionTestCase):
    def test_simultaneous_call_next_never_serves_same_token(self):
        owner = User.objects.create_user(
            username='concurrent@wkbn.test',
            email='concurrent@wkbn.test',
            password='StrongPassword123!',
        )
        token_obj, _ = Token.objects.get_or_create(user=owner)
        org = Organization.objects.create(owner=owner, name='Concurrent Clinic')
        queue = Queue.objects.create(
            organization=org,
            name='Parallel Desk',
            code_prefix='CON',
        )
        t1 = QueueToken.objects.create(
            queue=queue,
            token_number=1,
            token_code='CON-001',
            customer_name='User 1',
        )

        url = reverse('queue-call-next', kwargs={'pk': queue.pk})

        def fire_call():
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f'Token {token_obj.key}')
            try:
                return client.post(url)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(fire_call)
            f2 = pool.submit(fire_call)
            results = []
            for fut in (f1, f2):
                try:
                    results.append(fut.result())
                except Exception as exc:
                    results.append(exc)

        t1.refresh_from_db()
        # Exactly one call should have claimed CON-001 (called_count == 1)
        served_codes = [
            r.data['serving_token']['token_code']
            for r in results
            if hasattr(r, 'data') and r.data.get('serving_token')
        ]
        self.assertLessEqual(len(served_codes), 1)
        self.assertEqual(t1.called_count, 1)


class LiveCustomerExperienceTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username='step6@wkbn.test',
            email='step6@wkbn.test',
            password='StrongPassword123!',
        )
        self.owner_token, _ = Token.objects.get_or_create(user=self.owner)
        self.org = Organization.objects.create(
            owner=self.owner,
            name='City Care Diagnostics',
            category='Healthcare',
        )
        self.counter = ServiceCounter.objects.create(
            organization=self.org,
            name='Counter Alpha',
            is_active=True,
        )
        self.queue = Queue.objects.create(
            organization=self.org,
            counter=self.counter,
            name='Blood Sample Desk',
            code_prefix='BLD',
            max_capacity=2,
            avg_service_minutes=5,
        )

    def test_public_queue_detail_and_qr_url_correctness(self):
        # No credentials — completely public
        self.client.credentials()
        detail_url = reverse(
            'public-queue-detail',
            kwargs={'public_slug': self.queue.public_slug},
        )
        res = self.client.get(detail_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['name'], 'Blood Sample Desk')
        self.assertEqual(res.data['business_name'], 'City Care Diagnostics')
        self.assertEqual(res.data['counter_name'], 'Counter Alpha')
        self.assertEqual(res.data['availability_status'], 'OPEN')
        self.assertTrue(res.data['is_accepting_tokens'])
        self.assertEqual(res.data['public_join_path'], f'/q/{self.queue.public_slug}')
        # No owner email or internal database IDs leaked
        self.assertNotIn('id', res.data)
        self.assertNotIn('owner_id', res.data)

        # Authenticated queue serializer honors configurable FRONTEND_PUBLIC_URL
        with override_settings(FRONTEND_PUBLIC_URL='https://wkbn.example.com'):
            self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
            auth_q = self.client.get(
                reverse('queue-detail', kwargs={'pk': self.queue.pk})
            )
            self.assertEqual(auth_q.status_code, status.HTTP_200_OK)
            self.assertEqual(
                auth_q.data['public_join_url'],
                f'https://wkbn.example.com/q/{self.queue.public_slug}',
            )
            self.assertNotIn('/api/', auth_q.data['public_join_url'])

    def test_public_join_duplicate_prevention_capacity_and_paused_closed(self):
        self.client.credentials()
        join_url = reverse(
            'public-queue-join',
            kwargs={'public_slug': self.queue.public_slug},
        )
        req_id = str(uuid.uuid4())

        first = self.client.post(
            join_url,
            {
                'customer_name': 'Ananya',
                'customer_phone': '+91 98765 00001',
                'client_request_id': req_id,
            },
            format='json',
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(first.data['token_code'], 'BLD-001')
        self.assertFalse(first.data['duplicate_prevented'])
        self.assertIn('tracking_token', first.data)
        self.assertNotIn('id', first.data)
        self.assertNotIn('customer_phone', first.data)

        # Duplicate submission with same client_request_id returns existing token (200)
        dup_retry = self.client.post(
            join_url,
            {
                'customer_name': 'Ananya',
                'customer_phone': '+91 98765 00001',
                'client_request_id': req_id,
            },
            format='json',
        )
        self.assertEqual(dup_retry.status_code, status.HTTP_200_OK)
        self.assertTrue(dup_retry.data['duplicate_prevented'])
        self.assertEqual(dup_retry.data['token_code'], 'BLD-001')
        self.assertEqual(self.queue.tokens.count(), 1)

        # Second distinct customer fills max_capacity=2
        second = self.client.post(
            join_url,
            {'customer_name': 'Vikram', 'client_request_id': str(uuid.uuid4())},
            format='json',
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.data['token_code'], 'BLD-002')

        # Public detail now shows FULL
        pub_detail = self.client.get(
            reverse('public-queue-detail', kwargs={'public_slug': self.queue.public_slug})
        )
        self.assertEqual(pub_detail.data['availability_status'], 'FULL')
        self.assertFalse(pub_detail.data['is_accepting_tokens'])

        # 3rd join rejected
        third = self.client.post(
            join_url,
            {'customer_name': 'Sanya', 'client_request_id': str(uuid.uuid4())},
            format='json',
        )
        self.assertEqual(third.status_code, status.HTTP_400_BAD_REQUEST)

        # Paused & Closed queues reject joins
        self.queue.status = Queue.Status.PAUSED
        self.queue.max_capacity = 10
        self.queue.save()
        self.assertEqual(
            self.client.post(
                join_url,
                {'customer_name': 'Paused Guest', 'client_request_id': str(uuid.uuid4())},
                format='json',
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.queue.status = Queue.Status.CLOSED
        self.queue.save()
        self.assertEqual(
            self.client.post(
                join_url,
                {'customer_name': 'Closed Guest', 'client_request_id': str(uuid.uuid4())},
                format='json',
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_public_token_tracking_privacy_and_invalid_identifier(self):
        self.client.credentials()
        join_res = self.client.post(
            reverse('public-queue-join', kwargs={'public_slug': self.queue.public_slug}),
            {
                'customer_name': 'Riya',
                'customer_phone': '+91 91111 22222',
                'client_request_id': str(uuid.uuid4()),
            },
            format='json',
        )
        tracking_uuid = join_res.data['tracking_token']

        track_res = self.client.get(
            reverse('public-token-tracking', kwargs={'tracking_token': tracking_uuid})
        )
        self.assertEqual(track_res.status_code, status.HTTP_200_OK)
        self.assertEqual(track_res.data['token_code'], 'BLD-001')
        self.assertEqual(track_res.data['customer_name'], 'Riya')
        self.assertEqual(track_res.data['counter_name'], 'Counter Alpha')
        self.assertNotIn('id', track_res.data)
        self.assertNotIn('customer_phone', track_res.data)
        self.assertFalse(track_res.data['notification_capabilities']['delivery_enabled'])

        # Unknown UUID -> 404, non-UUID -> 404
        self.assertEqual(
            self.client.get(
                reverse('public-token-tracking', kwargs={'tracking_token': uuid.uuid4()})
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.get('/api/public/tokens/not-a-uuid/').status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_public_display_board_privacy_and_notification_events(self):
        self.client.credentials()
        join_url = reverse(
            'public-queue-join',
            kwargs={'public_slug': self.queue.public_slug},
        )
        t1_res = self.client.post(
            join_url,
            {
                'customer_name': 'Private Customer Name',
                'customer_phone': '+91 99999 88888',
                'client_request_id': str(uuid.uuid4()),
            },
            format='json',
        )
        t1_obj = QueueToken.objects.get(tracking_token=t1_res.data['tracking_token'])

        # Owner performs call-next, skip, recall, complete
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        self.client.post(reverse('queue-call-next', kwargs={'pk': self.queue.pk}))
        self.client.post(reverse('token-skip', kwargs={'pk': t1_obj.pk}))
        self.client.post(reverse('token-recall', kwargs={'pk': t1_obj.pk}))

        # Verify public display board exposes serving token & counter without customer PII
        self.client.credentials()
        display_res = self.client.get(
            reverse('public-display-board', kwargs={'org_slug': self.org.slug})
        )
        self.assertEqual(display_res.status_code, status.HTTP_200_OK)
        self.assertEqual(display_res.data['business']['name'], 'City Care Diagnostics')
        self.assertEqual(len(display_res.data['currently_serving']), 1)
        serving_item = display_res.data['currently_serving'][0]
        self.assertEqual(serving_item['token_code'], 'BLD-001')
        self.assertEqual(serving_item['counter_name'], 'Counter Alpha')
        self.assertNotIn('customer_name', serving_item)
        self.assertNotIn('customer_phone', serving_item)
        self.assertNotIn('id', serving_item)

        # Complete token and verify NotificationEvents recorded honestly without PII
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        self.client.post(reverse('token-complete', kwargs={'pk': t1_obj.pk}))

        notif_res = self.client.get(
            f"{reverse('notification-status')}?organization={self.org.pk}"
        )
        self.assertEqual(notif_res.status_code, status.HTTP_200_OK)
        self.assertFalse(notif_res.data['capabilities']['delivery_enabled'])
        events = notif_res.data['recent_events']
        event_types = {e['event_type'] for e in events}
        self.assertEqual(
            event_types,
            {'TOKEN_CALLED', 'TOKEN_SKIPPED', 'TOKEN_RECALLED', 'TOKEN_COMPLETED'},
        )
        for ev in events:
            self.assertEqual(ev['delivery_status'], NotificationEvent.DeliveryStatus.NOT_CONFIGURED)
            self.assertNotIn('99999', ev['detail_message'])
            self.assertNotIn('Private Customer', ev['detail_message'])

        # Unauthenticated access to notification audit log is rejected
        self.client.credentials()
        self.assertEqual(
            self.client.get(reverse('notification-status')).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class AnalyticsAndReportingTests(APITestCase):
    def setUp(self):
        self.owner_a = User.objects.create_user(
            username='analytics_a@wkbn.test',
            email='analytics_a@wkbn.test',
            password='StrongPassword123!',
        )
        self.token_a, _ = Token.objects.get_or_create(user=self.owner_a)
        self.org_a = Organization.objects.create(
            owner=self.owner_a,
            name='Analytics Care Center',
            category='Healthcare',
        )

        self.owner_b = User.objects.create_user(
            username='analytics_b@wkbn.test',
            email='analytics_b@wkbn.test',
            password='StrongPassword123!',
        )
        self.token_b, _ = Token.objects.get_or_create(user=self.owner_b)
        self.org_b = Organization.objects.create(
            owner=self.owner_b,
            name='Other Org Labs',
            category='Retail',
        )

        self.staff_user = User.objects.create_user(
            username='staff_an@wkbn.test',
            email='staff_an@wkbn.test',
            password='StaffPassword123!',
        )
        self.staff_token, _ = Token.objects.get_or_create(user=self.staff_user)
        self.staff = StaffMember.objects.create(
            organization=self.org_a,
            user=self.staff_user,
            full_name='Dr. Meera',
            email='staff_an@wkbn.test',
            role=StaffMember.Role.COUNTER_STAFF,
        )

        self.counter_1 = ServiceCounter.objects.create(
            organization=self.org_a,
            name='Counter A1',
            is_active=True,
        )
        self.counter_2 = ServiceCounter.objects.create(
            organization=self.org_a,
            name='Counter A2',
            is_active=True,
        )
        self.staff.counters.add(self.counter_1)

        self.queue_1 = Queue.objects.create(
            organization=self.org_a,
            counter=self.counter_1,
            name='Diagnostics',
            code_prefix='DIA',
            max_capacity=10,
            avg_service_minutes=5,
        )
        self.queue_2 = Queue.objects.create(
            organization=self.org_a,
            counter=self.counter_2,
            name='Pharmacy',
            code_prefix='PHM',
            max_capacity=5,
            avg_service_minutes=4,
        )
        self.queue_b = Queue.objects.create(
            organization=self.org_b,
            name='Org B Queue',
            code_prefix='OB',
        )

        self.tz = timezone.get_current_timezone()
        self.today = timezone.localdate()
        self.yesterday = self.today - timedelta(days=1)
        self.ten_days_ago = self.today - timedelta(days=10)

        # Create realistic database tokens across dates with exact timestamps
        # Token 1 (Today 10:00): Wait = 6 min, Service = 4 min, COMPLETED by staff_user at counter_1
        t1_join = timezone.make_aware(datetime.combine(self.today, time(10, 0)), self.tz)
        self.t1 = self._create_token_with_timestamps(
            queue=self.queue_1,
            num=1,
            code='DIA-001',
            name='Patient 1',
            phone='+91 98000 11111',
            status=QueueToken.Status.COMPLETED,
            counter=self.counter_1,
            joined_at=t1_join,
            served_at=t1_join + timedelta(minutes=6),
            completed_at=t1_join + timedelta(minutes=10),
        )
        self._log_history(self.t1, TokenHistory.Action.CALLED, self.staff_user, self.counter_1, t1_join + timedelta(minutes=6))
        self._log_history(self.t1, TokenHistory.Action.COMPLETED, self.staff_user, self.counter_1, t1_join + timedelta(minutes=10))

        # Token 2 (Today 10:30): Wait = 10 min, SKIPPED by staff_user at counter_1
        t2_join = timezone.make_aware(datetime.combine(self.today, time(10, 30)), self.tz)
        self.t2 = self._create_token_with_timestamps(
            queue=self.queue_1,
            num=2,
            code='DIA-002',
            name='Patient 2',
            phone='+91 98000 22222',
            status=QueueToken.Status.SKIPPED,
            counter=self.counter_1,
            joined_at=t2_join,
            served_at=t2_join + timedelta(minutes=10),
            skipped_at=t2_join + timedelta(minutes=11),
        )
        self._log_history(self.t2, TokenHistory.Action.CALLED, self.staff_user, self.counter_1, t2_join + timedelta(minutes=10))
        self._log_history(self.t2, TokenHistory.Action.SKIPPED, self.staff_user, self.counter_1, t2_join + timedelta(minutes=11))

        # Token 3 (Yesterday 14:00): Wait = 2 min, Service = 8 min, COMPLETED by owner_a at counter_2 (not staff_user)
        t3_join = timezone.make_aware(datetime.combine(self.yesterday, time(14, 0)), self.tz)
        self.t3 = self._create_token_with_timestamps(
            queue=self.queue_2,
            num=1,
            code='PHM-001',
            name='Patient 3',
            phone='',
            status=QueueToken.Status.COMPLETED,
            counter=self.counter_2,
            joined_at=t3_join,
            served_at=t3_join + timedelta(minutes=2),
            completed_at=t3_join + timedelta(minutes=10),
        )
        self._log_history(self.t3, TokenHistory.Action.CALLED, self.owner_a, self.counter_2, t3_join + timedelta(minutes=2))
        self._log_history(self.t3, TokenHistory.Action.COMPLETED, self.owner_a, self.counter_2, t3_join + timedelta(minutes=10))

        # Token 4 (10 days ago, CANCELLED, legacy unattributed without actor history)
        t4_join = timezone.make_aware(datetime.combine(self.ten_days_ago, time(9, 15)), self.tz)
        self.t4 = self._create_token_with_timestamps(
            queue=self.queue_2,
            num=2,
            code='PHM-002',
            name='Patient 4',
            phone='',
            status=QueueToken.Status.CANCELLED,
            counter=None,
            joined_at=t4_join,
        )

        # Token 5 (Today 11:00, live WAITING in queue_1)
        t5_join = timezone.make_aware(datetime.combine(self.today, time(11, 0)), self.tz)
        self.t5 = self._create_token_with_timestamps(
            queue=self.queue_1,
            num=3,
            code='DIA-003',
            name='Patient 5',
            phone='',
            status=QueueToken.Status.WAITING,
            counter=None,
            joined_at=t5_join,
        )

        # Org B token (must never appear in Org A analytics)
        self._create_token_with_timestamps(
            queue=self.queue_b,
            num=1,
            code='OB-001',
            name='Org B Customer',
            phone='',
            status=QueueToken.Status.COMPLETED,
            counter=None,
            joined_at=t1_join,
            served_at=t1_join + timedelta(minutes=1),
            completed_at=t1_join + timedelta(minutes=3),
        )

        self.overview_url = reverse('analytics-overview')
        self.trends_url = reverse('analytics-trends')
        self.perf_url = reverse('analytics-performance')
        self.export_url = reverse('analytics-export')

    def _create_token_with_timestamps(
        self,
        *,
        queue,
        num,
        code,
        name,
        phone,
        status,
        counter,
        joined_at,
        served_at=None,
        skipped_at=None,
        completed_at=None,
    ):
        tok = QueueToken.objects.create(
            queue=queue,
            token_number=num,
            token_code=code,
            customer_name=name,
            customer_phone=phone,
            status=status,
            served_by_counter=counter,
            served_at=served_at,
            skipped_at=skipped_at,
            completed_at=completed_at,
        )
        QueueToken.objects.filter(pk=tok.pk).update(joined_at=joined_at)
        tok.refresh_from_db()
        return tok

    def _log_history(self, token, action, actor, counter, created_at):
        h = TokenHistory.objects.create(
            token=token,
            action=action,
            actor=actor,
            counter=counter,
            from_status='',
            to_status=token.status,
        )
        TokenHistory.objects.filter(pk=h.pk).update(created_at=created_at)
        return h

    def test_overview_summary_and_date_filtering(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')

        # Today: t1 (COMPLETED, wait 6, svc 4), t2 (SKIPPED, wait 10), t5 (WAITING)
        today_res = self.client.get(
            f'{self.overview_url}?organization={self.org_a.pk}&preset=today'
        )
        self.assertEqual(today_res.status_code, status.HTTP_200_OK)
        live = today_res.data['live_snapshot']
        period = today_res.data['period_summary']
        self.assertEqual(live['waiting_now'], 1)
        self.assertEqual(live['serving_now'], 0)
        self.assertEqual(live['active_queues'], 2)
        self.assertEqual(live['active_counters'], 2)

        self.assertEqual(period['total_tokens'], 3)
        self.assertEqual(period['completed_tokens'], 1)
        self.assertEqual(period['skipped_tokens'], 1)
        self.assertEqual(period['waiting_tokens'], 1)
        self.assertEqual(period['completion_rate_percent'], 33.3)
        # Avg wait: (6 + 10) / 2 = 8.0m, Max wait = 10.0m, Avg service = 4.0m
        self.assertEqual(period['average_waiting_minutes'], 8.0)
        self.assertEqual(period['max_waiting_minutes'], 10.0)
        self.assertEqual(period['average_service_minutes'], 4.0)

        # Yesterday: t3 (COMPLETED, wait 2, svc 8)
        yest_res = self.client.get(
            f'{self.overview_url}?organization={self.org_a.pk}&preset=yesterday'
        )
        self.assertEqual(yest_res.status_code, status.HTTP_200_OK)
        self.assertEqual(yest_res.data['period_summary']['total_tokens'], 1)
        self.assertEqual(yest_res.data['period_summary']['average_waiting_minutes'], 2.0)
        self.assertEqual(yest_res.data['period_summary']['average_service_minutes'], 8.0)
        # Live snapshot still shows waiting_now=1 regardless of yesterday filter!
        self.assertEqual(yest_res.data['live_snapshot']['waiting_now'], 1)

        # Custom 30-day range includes t4 (CANCELLED)
        start_30 = (self.today - timedelta(days=29)).isoformat()
        end_30 = self.today.isoformat()
        custom_res = self.client.get(
            f'{self.overview_url}?organization={self.org_a.pk}&preset=custom&start_date={start_30}&end_date={end_30}'
        )
        self.assertEqual(custom_res.status_code, status.HTTP_200_OK)
        self.assertEqual(custom_res.data['period_summary']['total_tokens'], 5)
        self.assertEqual(custom_res.data['period_summary']['cancelled_tokens'], 1)

    def test_trends_peak_hours_and_busiest_days(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        res = self.client.get(
            f'{self.trends_url}?organization={self.org_a.pk}&preset=last_7_days'
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        # Daily: yesterday (1) and today (3)
        self.assertEqual(len(res.data['daily']), 2)
        self.assertGreaterEqual(len(res.data['weekly']), 1)
        self.assertGreaterEqual(len(res.data['monthly']), 1)

        # Hour 10:00 has 2 tokens (t1 + t2) -> busiest hour
        busiest_hours = [h['hour'] for h in res.data['busiest_hours']]
        self.assertIn(10, busiest_hours)
        # Quiet hours (1 token): 11:00 and 14:00
        quiet_hours = [h['hour'] for h in res.data['quiet_hours']]
        self.assertEqual(sorted(quiet_hours), [11, 14])
        # Today has 3 tokens vs yesterday 1 -> busiest day matches today's weekday
        today_django_weekday = (self.today.isoweekday() % 7) + 1
        self.assertEqual(res.data['busiest_days'][0]['weekday'], today_django_weekday)
        self.assertGreater(len(res.data['arrival_heatmap']), 0)

    def test_counter_staff_and_queue_performance(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        res = self.client.get(
            f'{self.perf_url}?organization={self.org_a.pk}&preset=last_30_days'
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Counter performance
        counters_by_name = {c['name']: c for c in res.data['counters']}
        c1 = counters_by_name['Counter A1']
        self.assertEqual(c1['tokens_handled'], 2)
        self.assertEqual(c1['completed_tokens'], 1)
        self.assertEqual(c1['skipped_tokens'], 1)
        self.assertEqual(c1['average_waiting_minutes'], 8.0)
        self.assertEqual(c1['average_service_minutes'], 4.0)
        self.assertEqual(c1['current_workload'], 1)

        c2 = counters_by_name['Counter A2']
        self.assertEqual(c2['tokens_handled'], 1)
        self.assertEqual(c2['completed_tokens'], 1)
        self.assertEqual(c2['average_service_minutes'], 8.0)

        # Staff performance (staff_user handled t1 + t2; owner_a handled t3; t4 unattributed)
        staff_row = res.data['staff'][0]
        self.assertEqual(staff_row['full_name'], 'Dr. Meera')
        self.assertEqual(staff_row['tokens_handled'], 2)
        self.assertEqual(staff_row['completed_tokens'], 1)
        self.assertEqual(staff_row['skipped_tokens'], 1)
        self.assertEqual(staff_row['average_service_minutes'], 4.0)

        attribution = res.data['staff_attribution']
        self.assertEqual(attribution['owner_handled_tokens'], 1)
        self.assertEqual(attribution['unattributed_tokens_count'], 1)

        # Queue performance
        queues_by_name = {q['name']: q for q in res.data['queues']}
        q1 = queues_by_name['Diagnostics']
        self.assertEqual(q1['total_joined'], 3)
        self.assertEqual(q1['completed'], 1)
        self.assertEqual(q1['skipped'], 1)
        self.assertEqual(q1['waiting'], 1)
        self.assertEqual(q1['max_waiting_minutes'], 10.0)
        self.assertEqual(q1['capacity_utilization_percent'], 10.0)

    def test_csv_and_pdf_exports_and_empty_reports(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        for report in (
            'token_history',
            'queue_performance',
            'counter_performance',
            'staff_performance',
            'period_summary',
        ):
            csv_res = self.client.get(
                f'{self.export_url}?organization={self.org_a.pk}&report={report}&export_format=csv&preset=last_30_days'
            )
            self.assertEqual(csv_res.status_code, status.HTTP_200_OK)
            self.assertIn('text/csv', csv_res['Content-Type'])
            csv_text = csv_res.content.decode('utf-8')
            self.assertNotIn('98000', csv_text)  # No customer phone exposed

            pdf_res = self.client.get(
                f'{self.export_url}?organization={self.org_a.pk}&report={report}&export_format=pdf&preset=last_30_days'
            )
            self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
            self.assertEqual(pdf_res['Content-Type'], 'application/pdf')
            self.assertTrue(pdf_res.content.startswith(b'%PDF-1.4'))
            self.assertIn(b'%%EOF', pdf_res.content)
            self.assertIn(b'Analytics Care Center', pdf_res.content)

        # Empty period report (far past date range)
        past_start = '2020-01-01'
        past_end = '2020-01-07'
        empty_overview = self.client.get(
            f'{self.overview_url}?organization={self.org_a.pk}&preset=custom&start_date={past_start}&end_date={past_end}'
        )
        self.assertEqual(empty_overview.status_code, status.HTTP_200_OK)
        self.assertEqual(empty_overview.data['period_summary']['total_tokens'], 0)
        self.assertIsNone(empty_overview.data['period_summary']['average_waiting_minutes'])

        empty_pdf = self.client.get(
            f'{self.export_url}?organization={self.org_a.pk}&report=token_history&export_format=pdf&preset=custom&start_date={past_start}&end_date={past_end}'
        )
        self.assertEqual(empty_pdf.status_code, status.HTTP_200_OK)
        self.assertIn(b'No records matched the selected reporting period.', empty_pdf.content)

    def test_invalid_date_ranges_unauthorized_and_cross_org_isolation(self):
        # Unauthenticated rejected
        self.client.credentials()
        for url in (self.overview_url, self.trends_url, self.perf_url, self.export_url):
            self.assertEqual(self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED)

        # Staff user (non-owner) rejected from owner analytics & exports
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.staff_token}')
        self.assertEqual(
            self.client.get(f'{self.overview_url}?organization={self.org_a.pk}').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Owner B cannot access Owner A's analytics or exports
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_b}')
        for url in (self.overview_url, self.trends_url, self.perf_url, self.export_url):
            self.assertEqual(
                self.client.get(f'{url}?organization={self.org_a.pk}').status_code,
                status.HTTP_403_FORBIDDEN,
            )

        # Invalid date ranges return 400
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        self.assertEqual(
            self.client.get(f'{self.overview_url}?organization={self.org_a.pk}&preset=invalid').status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get(
                f'{self.overview_url}?organization={self.org_a.pk}&preset=custom&start_date=2026-12-10&end_date=2026-12-01'
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get(
                f'{self.overview_url}?organization={self.org_a.pk}&preset=custom&start_date=bad-date&end_date=2026-12-10'
            ).status_code,
            status.HTTP_400_BAD_REQUEST,
        )


class NotificationAndCommunicationTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username='notif_owner@wkbn.test',
            email='notif_owner@wkbn.test',
            password='StrongPassword123!',
        )
        self.owner_token = Token.objects.create(user=self.owner).key

        self.manager_user = User.objects.create_user(
            username='notif_mgr@wkbn.test',
            email='notif_mgr@wkbn.test',
            password='StrongPassword123!',
        )
        self.manager_token = Token.objects.create(user=self.manager_user).key

        self.counter_user = User.objects.create_user(
            username='notif_staff@wkbn.test',
            email='notif_staff@wkbn.test',
            password='StrongPassword123!',
        )
        self.counter_token = Token.objects.create(user=self.counter_user).key

        self.other_owner = User.objects.create_user(
            username='notif_other@wkbn.test',
            email='notif_other@wkbn.test',
            password='StrongPassword123!',
        )
        self.other_token = Token.objects.create(user=self.other_owner).key

        self.org = Organization.objects.create(
            owner=self.owner,
            name='Metro Health Lab',
            category='Healthcare',
            email='hello@metro.test',
        )
        self.other_org = Organization.objects.create(
            owner=self.other_owner,
            name='Other Hub',
            category='Retail',
        )
        self.counter = ServiceCounter.objects.create(
            organization=self.org,
            name='Desk 1',
            is_active=True,
        )
        self.manager_staff = StaffMember.objects.create(
            organization=self.org,
            user=self.manager_user,
            full_name='Manager Mia',
            email='notif_mgr@wkbn.test',
            role=StaffMember.Role.MANAGER,
            is_active=True,
        )
        self.counter_staff = StaffMember.objects.create(
            organization=self.org,
            user=self.counter_user,
            full_name='Counter Carl',
            email='notif_staff@wkbn.test',
            role=StaffMember.Role.COUNTER_STAFF,
            is_active=True,
        )
        self.counter_staff.counters.add(self.counter)

        self.queue = Queue.objects.create(
            organization=self.org,
            counter=self.counter,
            name='Sample Collection',
            code_prefix='SMP',
            status=Queue.Status.OPEN,
            is_active=True,
            avg_service_minutes=5,
        )

        self.join_url = reverse(
            'public-queue-join', kwargs={'public_slug': self.queue.public_slug}
        )
        self.center_url = reverse('notification-center')
        self.settings_url = reverse('notification-settings')
        self.mark_all_url = reverse('notification-in-app-mark-all-read')

    def test_consent_not_assumed_from_phone_or_email_and_missing_providers(self):
        # Even when providers ARE configured, a customer with phone & email who does NOT opt in gets 0 deliveries
        with override_settings(
            WKBN_EMAIL_HOST='smtp.example.test',
            WKBN_SMS_PROVIDER='twilio',
            WKBN_TWILIO_ACCOUNT_SID='AC123',
            WKBN_TWILIO_AUTH_TOKEN='secret-token-xyz',
            WKBN_SMS_FROM_NUMBER='+15005550006',
        ):
            with patch('django.core.mail.EmailMultiAlternatives.send') as mock_mail_send, patch(
                'urllib.request.urlopen'
            ) as mock_urlopen:
                with self.captureOnCommitCallbacks(execute=True):
                    res = self.client.post(
                        self.join_url,
                        {
                            'customer_name': 'Silent Guest',
                            'customer_phone': '+919876543210',
                            'customer_email': 'silent@example.com',
                            'client_request_id': str(uuid.uuid4()),
                        },
                        format='json',
                    )
                self.assertEqual(res.status_code, status.HTTP_201_CREATED)
                mock_mail_send.assert_not_called()
                mock_urlopen.assert_not_called()
                self.assertFalse(res.data['notification_preferences']['email_opt_in'])
                self.assertFalse(res.data['notification_preferences']['sms_opt_in'])
                self.assertFalse(
                    NotificationEvent.objects.filter(
                        token__tracking_token=res.data['tracking_token'],
                        channel__in=['EMAIL', 'SMS'],
                    ).exists()
                )

        # Opting in without credentials records NOT_CONFIGURED honestly (never reports SENT)
        with self.captureOnCommitCallbacks(execute=True):
            opt_res = self.client.post(
                self.join_url,
                {
                    'customer_name': 'OptIn Guest',
                    'customer_phone': '+919811122334',
                    'customer_email': 'optin@example.com',
                    'email_opt_in': True,
                    'sms_opt_in': True,
                    'client_request_id': str(uuid.uuid4()),
                },
                format='json',
            )
        self.assertEqual(opt_res.status_code, status.HTTP_201_CREATED)
        token_events = NotificationEvent.objects.filter(
            token__tracking_token=opt_res.data['tracking_token']
        )
        self.assertEqual(token_events.count(), 1)  # default SMS enabled_events omits QUEUE_JOINED, EMAIL includes it
        ev = token_events.first()
        self.assertEqual(ev.channel, NotificationEvent.Channel.EMAIL)
        self.assertEqual(ev.delivery_status, NotificationEvent.DeliveryStatus.NOT_CONFIGURED)

    def test_mocked_email_and_sms_providers_success_and_failure_and_masking(self):
        mock_http_resp = MagicMock()
        mock_http_resp.status = 201
        mock_http_resp.read.return_value = json.dumps(
            {'sid': 'SM_TEST_9988', 'status': 'queued'}
        ).encode('utf-8')
        mock_http_cm = MagicMock()
        mock_http_cm.__enter__.return_value = mock_http_resp
        mock_http_cm.__exit__.return_value = False

        with override_settings(
            WKBN_EMAIL_HOST='smtp.example.test',
            WKBN_EMAIL_HOST_USER='smtp-user',
            WKBN_EMAIL_HOST_PASSWORD='super-secret-smtp-password',
            WKBN_SMS_PROVIDER='twilio',
            WKBN_TWILIO_ACCOUNT_SID='AC_SECRET_SID',
            WKBN_TWILIO_AUTH_TOKEN='twilio-super-secret-token',
            WKBN_SMS_FROM_NUMBER='+15005550006',
        ):
            # Enable QUEUE_JOINED on SMS too for this org
            self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token}')
            settings_patch = self.client.patch(
                f'{self.settings_url}?organization={self.org.pk}',
                {
                    'enabled_events': {
                        'EMAIL': ['QUEUE_JOINED', 'APPROACHING_TURN', 'TOKEN_CALLED', 'SERVICE_COMPLETED'],
                        'SMS': ['QUEUE_JOINED', 'APPROACHING_TURN', 'TOKEN_CALLED'],
                        'IN_APP': ['QUEUE_JOINED', 'APPROACHING_TURN', 'TOKEN_CALLED', 'SERVICE_COMPLETED', 'TOKEN_SKIPPED', 'QUEUE_PAUSED', 'QUEUE_RESUMED'],
                    }
                },
                format='json',
            )
            self.assertEqual(settings_patch.status_code, status.HTTP_200_OK)

            self.client.credentials()
            with patch('django.core.mail.EmailMultiAlternatives.send', return_value=1) as mock_mail_send, patch(
                'urllib.request.urlopen', return_value=mock_http_cm
            ) as mock_urlopen:
                with self.captureOnCommitCallbacks(execute=True):
                    join_res = self.client.post(
                        self.join_url,
                        {
                            'customer_name': 'Priya Sharma',
                            'customer_phone': '+91 98765 43210',
                            'customer_email': 'priya@example.com',
                            'email_opt_in': True,
                            'sms_opt_in': True,
                            'client_request_id': str(uuid.uuid4()),
                        },
                        format='json',
                    )
                self.assertEqual(join_res.status_code, status.HTTP_201_CREATED)
                self.assertEqual(mock_mail_send.call_count, 1)
                self.assertEqual(mock_urlopen.call_count, 1)

            events = NotificationEvent.objects.filter(
                token__tracking_token=join_res.data['tracking_token'],
                event_type=NotificationEvent.EventType.QUEUE_JOINED,
            )
            self.assertEqual(events.count(), 2)
            email_ev = events.get(channel=NotificationEvent.Channel.EMAIL)
            sms_ev = events.get(channel=NotificationEvent.Channel.SMS)
            self.assertEqual(email_ev.delivery_status, NotificationEvent.DeliveryStatus.SENT)
            self.assertTrue(email_ev.provider_message_id)
            self.assertNotIn('super-secret-smtp-password', email_ev.detail_message)
            self.assertEqual(sms_ev.delivery_status, NotificationEvent.DeliveryStatus.SENT)
            self.assertEqual(sms_ev.provider_message_id, 'SM_TEST_9988')
            # Privacy check: never expose full phone number in NotificationEvent text fields
            self.assertNotIn('98765', sms_ev.detail_message)
            self.assertIn('***3210', sms_ev.detail_message)

            # Now simulate SMTP failure + SMS rate limit failure on call-next
            self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token}')
            call_url = reverse('queue-call-next', kwargs={'pk': self.queue.pk})
            from urllib import error as urllib_error

            http_429 = urllib_error.HTTPError(
                url='https://api.twilio.com',
                code=429,
                msg='Too Many Requests',
                hdrs={},
                fp=io.BytesIO(b'Rate limit hit'),
            )
            with patch(
                'django.core.mail.EmailMultiAlternatives.send',
                side_effect=smtplib.SMTPException('Connection timed out'),
            ), patch('urllib.request.urlopen', side_effect=http_429):
                with self.captureOnCommitCallbacks(execute=True):
                    call_res = self.client.post(call_url)
                self.assertEqual(call_res.status_code, status.HTTP_200_OK)

            failed_events = NotificationEvent.objects.filter(
                token__tracking_token=join_res.data['tracking_token'],
                event_type=NotificationEvent.EventType.TOKEN_CALLED,
            )
            self.assertEqual(failed_events.count(), 2)
            for fev in failed_events:
                self.assertEqual(fev.delivery_status, NotificationEvent.DeliveryStatus.FAILED)
                self.assertEqual(fev.attempt_count, 1)
                self.assertIsNotNone(fev.next_retry_at)
                self.assertTrue(fev.failure_reason)

            # Retry failed email manually using mocked success
            failed_email = failed_events.get(channel=NotificationEvent.Channel.EMAIL)
            retry_url = reverse('notification-event-retry', kwargs={'pk': failed_email.pk})
            with patch('django.core.mail.EmailMultiAlternatives.send', return_value=1):
                retry_res = self.client.post(retry_url)
            self.assertEqual(retry_res.status_code, status.HTTP_200_OK)
            self.assertEqual(retry_res.data['event']['delivery_status'], NotificationEvent.DeliveryStatus.SENT)
            self.assertEqual(retry_res.data['event']['attempt_count'], 2)

    def test_approaching_turn_dedup_and_queue_pause_resume_and_deduplication(self):
        with override_settings(WKBN_EMAIL_HOST='smtp.example.test'):
            self.client.credentials()
            t_uuids = []
            for idx in range(4):
                with patch('django.core.mail.EmailMultiAlternatives.send', return_value=1):
                    with self.captureOnCommitCallbacks(execute=True):
                        r = self.client.post(
                            self.join_url,
                            {
                                'customer_name': f'Guest {idx}',
                                'customer_email': f'guest{idx}@example.com',
                                'email_opt_in': True,
                                'client_request_id': str(uuid.uuid4()),
                            },
                            format='json',
                        )
                self.assertEqual(r.status_code, status.HTTP_201_CREATED)
                t_uuids.append(r.data['tracking_token'])

            # Call token 1 -> waiting tokens 2 and 3 are within threshold=2 and should receive APPROACHING_TURN once
            self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token}')
            call_url = reverse('queue-call-next', kwargs={'pk': self.queue.pk})
            with patch('django.core.mail.EmailMultiAlternatives.send', return_value=1):
                with self.captureOnCommitCallbacks(execute=True):
                    self.client.post(call_url)

            t3_obj = QueueToken.objects.get(tracking_token=t_uuids[2])
            self.assertEqual(
                NotificationEvent.objects.filter(
                    token=t3_obj,
                    event_type=NotificationEvent.EventType.APPROACHING_TURN,
                    channel=NotificationEvent.Channel.EMAIL,
                ).count(),
                1,
            )

            # Polling tracking endpoint repeatedly must NEVER emit duplicate approaching-turn emails
            self.client.credentials()
            track_url = reverse('public-token-tracking', kwargs={'tracking_token': t_uuids[2]})
            for _ in range(3):
                self.assertEqual(self.client.get(track_url).status_code, status.HTTP_200_OK)

            # Advancing queue again must NOT duplicate APPROACHING_TURN for token 3
            self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token}')
            with patch('django.core.mail.EmailMultiAlternatives.send', return_value=1):
                with self.captureOnCommitCallbacks(execute=True):
                    self.client.post(call_url)
            self.assertEqual(
                NotificationEvent.objects.filter(
                    token=t3_obj,
                    event_type=NotificationEvent.EventType.APPROACHING_TURN,
                    channel=NotificationEvent.Channel.EMAIL,
                ).count(),
                1,
            )

            # Direct dedup idempotency test on record_token_event
            ev_list_1 = notification_service.record_token_event(
                t3_obj, NotificationEvent.EventType.APPROACHING_TURN
            )
            self.assertEqual(ev_list_1, [])

            # Pause & Resume queue emit QUEUE_PAUSED / QUEUE_RESUMED in-app notifications
            pause_url = reverse('queue-pause', kwargs={'pk': self.queue.pk})
            resume_url = reverse('queue-resume', kwargs={'pk': self.queue.pk})
            self.assertEqual(self.client.post(pause_url).status_code, status.HTTP_200_OK)
            self.assertEqual(self.client.post(resume_url).status_code, status.HTTP_200_OK)
            titles = list(
                InAppNotification.objects.filter(recipient=self.owner).values_list('title', flat=True)
            )
            self.assertTrue(any('paused' in t.lower() for t in titles))
            self.assertTrue(any('resumed' in t.lower() for t in titles))

    def test_public_customer_preferences_and_privacy(self):
        res = self.client.post(
            self.join_url,
            {
                'customer_name': 'Preference Customer',
                'customer_phone': '+919900112233',
                'client_request_id': str(uuid.uuid4()),
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        tracking_uuid = res.data['tracking_token']
        pref_url = reverse(
            'public-token-preferences', kwargs={'tracking_token': tracking_uuid}
        )

        get_res = self.client.get(pref_url)
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertFalse(get_res.data['preferences']['sms_opt_in'])
        self.assertEqual(get_res.data['preferences']['masked_phone'], '***2233')
        self.assertNotIn('9900112233', json.dumps(get_res.data))
        self.assertNotIn('"id"', json.dumps(get_res.data))

        # Enabling email opt-in without email returns 400
        bad_patch = self.client.patch(pref_url, {'email_opt_in': True}, format='json')
        self.assertEqual(bad_patch.status_code, status.HTTP_400_BAD_REQUEST)

        # Providing email and toggling alerts succeeds
        ok_patch = self.client.patch(
            pref_url,
            {
                'email_opt_in': True,
                'customer_email': 'pref@example.com',
                'sms_opt_in': True,
                'approaching_turn_alerts': False,
            },
            format='json',
        )
        self.assertEqual(ok_patch.status_code, status.HTTP_200_OK)
        self.assertTrue(ok_patch.data['preferences']['email_opt_in'])
        self.assertTrue(ok_patch.data['preferences']['sms_opt_in'])
        self.assertFalse(ok_patch.data['preferences']['approaching_turn_alerts'])
        self.assertEqual(ok_patch.data['preferences']['masked_email'], 'p***@example.com')

        # Invalid/unknown UUID rejected cleanly
        self.assertEqual(
            self.client.get(f'/api/public/tokens/{uuid.uuid4()}/preferences/').status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.get('/api/public/tokens/not-a-uuid/preferences/').status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_in_app_center_permissions_settings_secrets_and_org_isolation(self):
        # Generate join & call events for self.org
        res = self.client.post(
            self.join_url,
            {
                'customer_name': 'Center Guest',
                'client_request_id': str(uuid.uuid4()),
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        # Owner checks Notification Center
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token}')
        center_res = self.client.get(f'{self.center_url}?organization={self.org.pk}')
        self.assertEqual(center_res.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(center_res.data['unread_count'], 1)
        self.assertTrue(center_res.data['can_manage_settings'])
        first_id = center_res.data['in_app_notifications'][0]['id']

        # Mark one as read
        read_res = self.client.post(
            reverse('notification-in-app-read', kwargs={'pk': first_id})
        )
        self.assertEqual(read_res.status_code, status.HTTP_200_OK)
        self.assertTrue(read_res.data['is_read'])

        # Counter staff cannot mark owner's in-app item read
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.counter_token}')
        self.assertEqual(
            self.client.post(
                reverse('notification-in-app-read', kwargs={'pk': first_id})
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        # Counter staff CAN view their own inbox & org center, CANNOT modify org settings
        staff_center = self.client.get(f'{self.center_url}?organization={self.org.pk}')
        self.assertEqual(staff_center.status_code, status.HTTP_200_OK)
        self.assertFalse(staff_center.data['can_manage_settings'])
        self.assertEqual(
            self.client.patch(
                f'{self.settings_url}?organization={self.org.pk}',
                {'sms_enabled': False},
                format='json',
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Manager CAN update org notification settings, no secrets exposed
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.manager_token}')
        with override_settings(
            WKBN_EMAIL_HOST_PASSWORD='secret-password-never-leak',
            WKBN_TWILIO_AUTH_TOKEN='secret-twilio-never-leak',
        ):
            mgr_patch = self.client.patch(
                f'{self.settings_url}?organization={self.org.pk}',
                {'sms_enabled': False, 'max_retry_attempts': 4},
                format='json',
            )
        self.assertEqual(mgr_patch.status_code, status.HTTP_200_OK)
        self.assertFalse(mgr_patch.data['sms_enabled'])
        self.assertEqual(mgr_patch.data['max_retry_attempts'], 4)
        dumped = json.dumps(mgr_patch.data)
        self.assertNotIn('secret-password-never-leak', dumped)
        self.assertNotIn('secret-twilio-never-leak', dumped)

        # Mark all read for manager
        mark_all_res = self.client.post(
            f'{self.mark_all_url}?organization={self.org.pk}'
        )
        self.assertEqual(mark_all_res.status_code, status.HTTP_200_OK)

        # Other org owner is completely blocked from self.org's notifications & settings
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.other_token}')
        self.assertEqual(
            self.client.get(f'{self.center_url}?organization={self.org.pk}').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(f'{self.settings_url}?organization={self.org.pk}').status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_async_worker_atomic_claim_stale_recovery_and_bounded_retries(self):
        with override_settings(
            WKBN_NOTIFICATION_ASYNC_WORKER=True,
            WKBN_EMAIL_HOST='smtp.example.test',
        ):
            res = self.client.post(
                self.join_url,
                {
                    'customer_name': 'Worker Guest',
                    'customer_email': 'worker@example.com',
                    'email_opt_in': True,
                    'client_request_id': str(uuid.uuid4()),
                },
                format='json',
            )
            self.assertEqual(res.status_code, status.HTTP_201_CREATED)
            ev = NotificationEvent.objects.get(
                token__tracking_token=res.data['tracking_token'],
                channel=NotificationEvent.Channel.EMAIL,
            )
            self.assertEqual(ev.delivery_status, NotificationEvent.DeliveryStatus.PENDING)
            self.assertEqual(ev.attempt_count, 0)

            # Duplicate worker atomic claim: first claims cleanly, second returns None
            claimed_1 = notification_service._claim_event_for_processing(ev.pk)
            claimed_2 = notification_service._claim_event_for_processing(ev.pk)
            self.assertIsNotNone(claimed_1)
            self.assertIsNone(claimed_2)

            # Simulate worker crash leaving PROCESSING older than stale threshold -> recover + process
            NotificationEvent.objects.filter(pk=ev.pk).update(
                delivery_status=NotificationEvent.DeliveryStatus.PROCESSING,
                processing_started_at=timezone.now() - timedelta(seconds=600),
                attempt_count=1,
            )
            with patch('django.core.mail.EmailMultiAlternatives.send', return_value=1) as mock_send:
                out = io.StringIO()
                call_command('process_notifications', '--once', stdout=out)
                self.assertEqual(mock_send.call_count, 1)

            ev.refresh_from_db()
            self.assertEqual(ev.delivery_status, NotificationEvent.DeliveryStatus.SENT)
            self.assertIn('recovered=1 processed=1 sent=1', out.getvalue())

            # Bounded retry enforcement: event at max_attempts cannot be retried again
            NotificationEvent.objects.filter(pk=ev.pk).update(
                delivery_status=NotificationEvent.DeliveryStatus.FAILED,
                attempt_count=ev.max_attempts,
            )
            self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token}')
            retry_res = self.client.post(
                reverse('notification-event-retry', kwargs={'pk': ev.pk})
            )
            self.assertEqual(retry_res.status_code, status.HTTP_400_BAD_REQUEST)


class NotificationTransactionSafetyTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username='tx_owner@wkbn.test',
            email='tx_owner@wkbn.test',
            password='StrongPassword123!',
        )
        self.org = Organization.objects.create(owner=self.owner, name='TX Org')
        self.queue = Queue.objects.create(
            organization=self.org,
            name='TX Queue',
            code_prefix='TX',
            status=Queue.Status.OPEN,
            is_active=True,
        )
        self.token = QueueToken.objects.create(
            queue=self.queue,
            token_number=1,
            token_code='TX-001',
            customer_name='Rollback Guest',
            customer_email='rollback@example.com',
        )
        CustomerNotificationPreference.objects.create(
            token=self.token,
            email_opt_in=True,
        )

    def test_transaction_rollback_prevents_notification_dispatch_and_records(self):
        with override_settings(WKBN_EMAIL_HOST='smtp.example.test'):
            with patch('django.core.mail.EmailMultiAlternatives.send') as mock_mail_send:
                try:
                    with transaction.atomic():
                        notification_service.record_token_event(
                            self.token,
                            NotificationEvent.EventType.TOKEN_CALLED,
                        )
                        raise RuntimeError('Simulated DB rollback')
                except RuntimeError:
                    pass

                mock_mail_send.assert_not_called()
                self.assertEqual(NotificationEvent.objects.filter(token=self.token).count(), 0)
                self.assertEqual(InAppNotification.objects.filter(token=self.token).count(), 0)


class Step9SecurityAndProductionTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner_a = User.objects.create_user(
            username='sec_a@wkbn.test',
            email='sec_a@wkbn.test',
            password='StrongPassword123!',
        )
        self.token_a = Token.objects.create(user=self.owner_a).key
        self.owner_b = User.objects.create_user(
            username='sec_b@wkbn.test',
            email='sec_b@wkbn.test',
            password='StrongPassword123!',
        )
        self.token_b = Token.objects.create(user=self.owner_b).key

        self.org_a = Organization.objects.create(owner=self.owner_a, name='Alpha Clinic')
        self.org_b = Organization.objects.create(owner=self.owner_b, name='Beta Clinic')
        self.counter_a = ServiceCounter.objects.create(
            organization=self.org_a, name='Counter A1', is_active=True
        )
        self.queue_a = Queue.objects.create(
            organization=self.org_a,
            counter=self.counter_a,
            name='Alpha Triage',
            code_prefix='ALP',
            status=Queue.Status.OPEN,
            is_active=True,
        )
        self.token_obj = QueueToken.objects.create(
            queue=self.queue_a,
            token_number=1,
            token_code='ALP-001',
            customer_name='Secret Guest',
            customer_phone='+919800001111',
            customer_email='secret@example.com',
        )

    def test_token_tracking_enumeration_and_bola_hardening(self):
        # Unauthenticated numeric ID lookup blocked (404)
        self.client.credentials()
        res_num = self.client.get(
            reverse('token-tracking', kwargs={'identifier': str(self.token_obj.pk)})
        )
        self.assertEqual(res_num.status_code, status.HTTP_404_NOT_FOUND)

        # Unauthenticated token_code lookup strips tracking_token UUID, IDs, phone, email
        res_code = self.client.get(
            reverse('token-tracking', kwargs={'identifier': 'ALP-001'})
        )
        self.assertEqual(res_code.status_code, status.HTTP_200_OK)
        self.assertNotIn('tracking_token', res_code.data)
        self.assertNotIn('tracking_path', res_code.data)
        self.assertNotIn('tracking_url', res_code.data)
        self.assertNotIn('id', res_code.data)
        self.assertNotIn('customer_phone', res_code.data)
        self.assertNotIn('customer_email', res_code.data)

        # Authenticated cross-organization user cannot view Org A's token by code or ID
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_b}')
        res_b_id = self.client.get(
            reverse('token-tracking', kwargs={'identifier': str(self.token_obj.pk)})
        )
        self.assertEqual(res_b_id.status_code, status.HTTP_403_FORBIDDEN)

    def test_file_upload_security_rejects_malicious_svg_and_spoofed_png(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        detail_url = reverse('organization-detail', kwargs={'pk': self.org_a.pk})

        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir, WKBN_SERVE_MEDIA_DIRECTLY=True):
                # 1. Reject SVG containing <script>
                evil_svg = SimpleUploadedFile(
                    'xss.svg',
                    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
                    content_type='image/svg+xml',
                )
                r1 = self.client.patch(detail_url, {'logo_file': evil_svg}, format='multipart')
                self.assertEqual(r1.status_code, status.HTTP_400_BAD_REQUEST)

                # 2. Reject SVG with onload attribute
                onload_svg = SimpleUploadedFile(
                    'onload.svg',
                    b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><rect width="10" height="10"/></svg>',
                    content_type='image/svg+xml',
                )
                r2 = self.client.patch(detail_url, {'logo_file': onload_svg}, format='multipart')
                self.assertEqual(r2.status_code, status.HTTP_400_BAD_REQUEST)

                # 3. Reject HTML disguised as .png (magic byte validation)
                fake_png = SimpleUploadedFile(
                    'evil.png',
                    b'<html><body><script>alert(1)</script></body></html>',
                    content_type='image/png',
                )
                r3 = self.client.patch(detail_url, {'logo_file': fake_png}, format='multipart')
                self.assertEqual(r3.status_code, status.HTTP_400_BAD_REQUEST)

                # 4. Reject javascript: logo URL
                r4 = self.client.patch(
                    detail_url, {'logo': 'javascript:alert(1)'}, format='json'
                )
                self.assertEqual(r4.status_code, status.HTTP_400_BAD_REQUEST)

                # 5. Accept valid PNG magic header & randomize stored filename (UUID)
                valid_png = SimpleUploadedFile(
                    'client-secret-filename.png',
                    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR',
                    content_type='image/png',
                )
                r5 = self.client.patch(detail_url, {'logo_file': valid_png}, format='multipart')
                self.assertEqual(r5.status_code, status.HTTP_200_OK)
                self.assertIn('/media/organization_logos/', r5.data['logo_display_url'])
                self.assertNotIn('client-secret-filename', r5.data['logo_display_url'])

                # 6. Verify safe media headers (nosniff + SVG CSP sandbox)
                safe_svg = SimpleUploadedFile(
                    'clean.svg',
                    b'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><circle cx="8" cy="8" r="6"/></svg>',
                    content_type='image/svg+xml',
                )
                r6 = self.client.patch(detail_url, {'logo_file': safe_svg}, format='multipart')
                self.assertEqual(r6.status_code, status.HTTP_200_OK)
                self.org_a.refresh_from_db()
                media_res = self.client.get(f'/media/{self.org_a.logo_file.name}')
                self.assertEqual(media_res.status_code, status.HTTP_200_OK)
                self.assertEqual(media_res['X-Content-Type-Options'], 'nosniff')
                self.assertIn("default-src 'none'", media_res['Content-Security-Policy'])

    def test_rate_limiting_enforced_on_login_and_preferences_mutations(self):
        from django.core.cache import cache

        cache.clear()
        self.client.credentials()
        login_url = reverse('auth-login')
        hit_429 = False
        for _ in range(18):
            res = self.client.post(
                login_url,
                {'email': 'sec_a@wkbn.test', 'password': 'WrongPassword!'},
                format='json',
            )
            if res.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                hit_429 = True
                break
        self.assertTrue(hit_429)

        cache.clear()
        pref_url = reverse(
            'public-token-preferences',
            kwargs={'tracking_token': self.token_obj.tracking_token},
        )
        pref_429 = False
        for _ in range(34):
            res = self.client.patch(
                pref_url, {'queue_status_updates': True}, format='json'
            )
            if res.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                pref_429 = True
                break
        self.assertTrue(pref_429)
        cache.clear()

    def test_constant_query_counts_and_optional_pagination(self):
        for i in range(4):
            org = Organization.objects.create(owner=self.owner_a, name=f'Perf Org {i}')
            c = ServiceCounter.objects.create(organization=org, name=f'Perf C {i}')
            for j in range(3):
                Queue.objects.create(
                    organization=org, counter=c, name=f'Perf Q {i}-{j}', code_prefix=f'P{i}{j}'
                )

        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token_a}')
        with CaptureQueriesContext(connection) as q_ctx:
            q_res = self.client.get(reverse('queue-list-create'))
        self.assertEqual(q_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(q_res.data), 13)
        self.assertLessEqual(len(q_ctx), 5)

        with CaptureQueriesContext(connection) as o_ctx:
            o_res = self.client.get(reverse('organization-list-create'))
        self.assertEqual(o_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(o_res.data), 5)
        self.assertLessEqual(len(o_ctx), 5)

        # Optional pagination via ?page=1&page_size=3
        paged = self.client.get(f"{reverse('queue-list-create')}?page=1&page_size=3")
        self.assertEqual(paged.status_code, status.HTTP_200_OK)
        self.assertEqual(paged.data['count'], 13)
        self.assertEqual(len(paged.data['results']), 3)

    def test_exception_handler_masks_unhandled_500_in_production(self):
        from core.exceptions import wkbn_exception_handler
        from rest_framework.test import APIRequestFactory

        rf = APIRequestFactory()
        req = rf.get('/api/queues/')
        with override_settings(DEBUG=False):
            resp = wkbn_exception_handler(
                RuntimeError('sensitive internal sql error'),
                {'request': req, 'view': self},
            )
        self.assertEqual(resp.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertNotIn('sensitive internal sql error', str(resp.data))


class Step10DeploymentConfigTests(APITestCase):
    def test_health_check_exempt_from_ssl_redirect_in_production_mode(self):
        with override_settings(
            DEBUG=False,
            SECURE_SSL_REDIRECT=True,
            SECURE_REDIRECT_EXEMPT=[r'^api/health/?$'],
        ):
            res = self.client.get(reverse('api-health'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['status'], 'ok')
        self.assertEqual(res.data['database'], 'ok')

    def test_production_env_parsing_and_s3_fail_closed(self):
        import importlib
        import config.settings as proj_settings

        original_env = {
            k: os.environ.get(k)
            for k in (
                'DJANGO_DEBUG',
                'DJANGO_SECRET_KEY',
                'DJANGO_ALLOWED_HOSTS',
                'DATABASE_URL',
                'WKBN_MEDIA_STORAGE',
                'AWS_STORAGE_BUCKET_NAME',
                'RENDER',
                'RENDER_EXTERNAL_HOSTNAME',
            )
        }
        try:
            os.environ['DJANGO_DEBUG'] = 'False'
            os.environ['DJANGO_SECRET_KEY'] = 'a' * 40
            os.environ['DATABASE_URL'] = (
                'postgresql://wkbn_user:pw123@pg.render.internal:5432/wkbn?sslmode=require'
            )
            os.environ['RENDER'] = 'True'
            os.environ['RENDER_EXTERNAL_HOSTNAME'] = 'wkbn-api.onrender.com'
            os.environ['WKBN_MEDIA_STORAGE'] = 's3'
            os.environ['AWS_STORAGE_BUCKET_NAME'] = 'wkbn-media-test'

            reloaded = importlib.reload(proj_settings)
            self.assertFalse(reloaded.DEBUG)
            self.assertIn('wkbn-api.onrender.com', reloaded.ALLOWED_HOSTS)
            self.assertEqual(
                reloaded.DATABASES['default']['ENGINE'],
                'django.db.backends.postgresql',
            )
            self.assertEqual(reloaded.DATABASES['default']['NAME'], 'wkbn')
            self.assertEqual(
                reloaded.DATABASES['default']['OPTIONS']['sslmode'], 'require'
            )
            self.assertEqual(
                reloaded.STORAGES['default']['BACKEND'],
                'storages.backends.s3.S3Storage',
            )
            self.assertEqual(
                reloaded.STORAGES['staticfiles']['BACKEND'],
                'whitenoise.storage.CompressedStaticFilesStorage',
            )

            # Fail closed if S3 storage selected without bucket name
            os.environ['AWS_STORAGE_BUCKET_NAME'] = ''
            with self.assertRaises(Exception):
                importlib.reload(proj_settings)
        finally:
            for k, v in original_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            importlib.reload(proj_settings)
