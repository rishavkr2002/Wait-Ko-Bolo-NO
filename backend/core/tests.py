"""API tests for Wait Ko Bolo NO (WKBN) foundation."""

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Organization, Queue, QueueToken


class FoundationAPITests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(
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
