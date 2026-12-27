from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Appointment,
    AppointmentReview,
    NewsArticle,
    User,
    generate_time_slots,
    get_available_slots,
)


class ClinicModelTests(TestCase):
    def setUp(self):
        self.patient = User.objects.create_user(
            username='patient', password='StrongPassword123!', role='patient', full_name='Тестовый Пациент'
        )
        self.doctor = User.objects.create_user(
            username='doctor', password='StrongPassword123!', role='doctor', full_name='Тестовый Врач', specialty='Терапевт'
        )
        self.appointment_date = timezone.localdate() + timedelta(days=7)

    def create_appointment(self, **kwargs):
        values = {
            'patient': self.patient,
            'doctor': self.doctor,
            'appt_date': self.appointment_date,
            'appt_time': '09:00',
            'snils': '123-456-789 01',
        }
        values.update(kwargs)
        return Appointment.objects.create(**values)

    def test_user_role_properties(self):
        self.assertTrue(self.patient.is_patient)
        self.assertFalse(self.patient.is_doctor)
        self.assertTrue(self.doctor.is_doctor)
        self.assertFalse(self.doctor.is_patient)

    def test_time_slots_are_generated_every_fifteen_minutes(self):
        slots = generate_time_slots()

        self.assertEqual(len(slots), 41)
        self.assertEqual(slots[0], '08:00')
        self.assertEqual(slots[-1], '18:00')
        self.assertEqual(slots[1], '08:15')

    def test_booked_slot_is_not_available(self):
        self.create_appointment(appt_time='10:00')

        slots = get_available_slots(self.doctor.id, self.appointment_date)

        self.assertNotIn('10:00', slots)
        self.assertIn('10:15', slots)

    def test_same_doctor_slot_cannot_be_booked_twice(self):
        self.create_appointment(appt_time='11:00')
        another_patient = User.objects.create_user(
            username='patient2', password='StrongPassword123!', role='patient'
        )
        duplicate = Appointment(
            patient=another_patient,
            doctor=self.doctor,
            appt_date=self.appointment_date,
            appt_time='11:00',
            snils='123-456-789 02',
        )

        with self.assertRaises(ValidationError):
            duplicate.validate_constraints()

    def test_review_must_belong_to_appointment_patient(self):
        appointment = self.create_appointment()
        other_patient = User.objects.create_user(
            username='patient3', password='StrongPassword123!', role='patient'
        )
        review = AppointmentReview(
            appointment=appointment, patient=other_patient, rating=5, text='Чужой отзыв'
        )

        with self.assertRaises(ValidationError):
            review.full_clean()


class ClinicAccessTests(TestCase):
    def setUp(self):
        self.patient = User.objects.create_user(
            username='patient', password='StrongPassword123!', role='patient', full_name='Пациент'
        )
        self.doctor = User.objects.create_user(
            username='doctor', password='StrongPassword123!', role='doctor', full_name='Врач'
        )
        self.appointment = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            appt_date=timezone.localdate() + timedelta(days=7),
            appt_time='10:00',
            snils='123-456-789 01',
        )

    def test_home_page_is_public(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse('dashboard'))
        self.assertRedirects(response, f'{reverse("login")}?next={reverse("dashboard")}')

    def test_patient_cannot_open_doctor_schedule(self):
        self.client.force_login(self.patient)
        response = self.client.get(reverse('doctor_schedule'))
        self.assertEqual(response.status_code, 403)

    def test_doctor_cannot_open_patient_booking(self):
        self.client.force_login(self.doctor)
        response = self.client.get(reverse('book'))
        self.assertEqual(response.status_code, 403)

    def test_doctor_can_write_own_appointment_report(self):
        self.client.force_login(self.doctor)
        response = self.client.post(
            reverse('write_report', args=[self.appointment.pk]),
            {'report': 'Жалоб нет. Рекомендовано наблюдение.'},
        )

        self.assertRedirects(response, reverse('doctor_schedule'))
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.report, 'Жалоб нет. Рекомендовано наблюдение.')
        self.assertTrue(self.appointment.visited)

    def test_patient_cannot_write_doctor_report(self):
        self.client.force_login(self.patient)
        response = self.client.post(
            reverse('write_report', args=[self.appointment.pk]),
            {'report': 'Попытка изменить протокол'},
        )

        self.assertEqual(response.status_code, 403)
        self.appointment.refresh_from_db()
        self.assertFalse(self.appointment.report)

    def test_patient_can_book_future_appointment(self):
        self.client.force_login(self.patient)
        date = (timezone.localdate() + timedelta(days=14)).isoformat()
        response = self.client.post(
            reverse('book'),
            {
                'doctor': self.doctor.pk,
                'appt_date': date,
                'appt_time': '08:00',
                'snils': '12345678901',
            },
        )

        self.assertRedirects(response, reverse('my_appointments'))
        self.assertTrue(
            Appointment.objects.filter(
                patient=self.patient, doctor=self.doctor, appt_date=date, appt_time='08:00'
            ).exists()
        )

    def test_slots_ajax_returns_available_slots_for_patient(self):
        self.client.force_login(self.patient)
        date = (timezone.localdate() + timedelta(days=14)).isoformat()
        response = self.client.get(
            reverse('get_slots'), {'doctor_id': self.doctor.pk, 'date': date}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('08:00', response.json()['slots'])


class ReviewAndNewsTests(TestCase):
    def setUp(self):
        self.patient = User.objects.create_user(
            username='patient', password='StrongPassword123!', role='patient', full_name='Пациент'
        )
        self.doctor = User.objects.create_user(
            username='doctor', password='StrongPassword123!', role='doctor', full_name='Врач'
        )
        self.past_appointment = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            appt_date=timezone.localdate() - timedelta(days=1),
            appt_time='10:00',
            snils='123-456-789 01',
            visited=True,
            report='Осмотр завершён.',
        )

    def test_patient_can_leave_review_after_visited_appointment(self):
        self.client.force_login(self.patient)
        response = self.client.post(
            reverse('review_appointment', args=[self.past_appointment.pk]),
            {'rating': 5, 'text': 'Врач подробно всё объяснил.'},
        )

        self.assertRedirects(response, reverse('my_appointments'))
        review = AppointmentReview.objects.get(appointment=self.past_appointment)
        self.assertEqual(review.rating, 5)
        self.assertFalse(review.is_published)

    def test_unvisited_appointment_cannot_be_reviewed(self):
        self.past_appointment.visited = False
        self.past_appointment.save(update_fields=['visited'])
        self.client.force_login(self.patient)
        response = self.client.get(reverse('review_appointment', args=[self.past_appointment.pk]))

        self.assertRedirects(response, reverse('my_appointments'))
        self.assertFalse(AppointmentReview.objects.exists())

    def test_public_home_hides_unpublished_news(self):
        NewsArticle.objects.create(title='Черновик', content='Скрытый текст', is_published=False)
        NewsArticle.objects.create(title='Публичная новость', content='Видимый текст', is_published=True)
        response = self.client.get(reverse('home'))

        self.assertContains(response, 'Публичная новость')
        self.assertNotContains(response, 'Черновик')
