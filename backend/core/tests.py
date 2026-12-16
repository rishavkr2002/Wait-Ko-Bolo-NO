"""API tests for Wait Ko Bolo NO (WKBN) authentication, ownership, and queues."""

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Organization, Queue, QueueToken

User = get_user_model()


class AuthenticationAndOwnershipTests(APITestCase):
    def setUp(self):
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
