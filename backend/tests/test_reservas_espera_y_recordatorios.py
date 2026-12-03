"""Lista de espera de las zonas comunes, recordatorios de reservas y vista del día para portería."""

import unittest
from datetime import datetime, timedelta, timezone

from extensions import db
from models import Notification, Reservation, ReservationWaitlist
from services.alert_service import alert_reservation_reminders, run_alerts
from time_utils import colombia_today
from tests.test_reservations import ReservationTestCase


def _utc_for(day, hour, minute=0):
    """La hora de Colombia (UTC-5) de ``day`` como un instante en UTC."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc) + timedelta(hours=5)


class WaitlistTests(ReservationTestCase):
    def setUp(self):
        super().setUp()
        self.create_request(slot="10:00-12:00")  # la reserva de «Resident» aparta el horario

    def join(self, user, slot="10:00-12:00", day=None):
        return self.client.post(
            "/api/reservations/waitlist",
            headers=self.headers(user),
            json={"commonAreaId": self.area.id, "date": day or self.future_date, "timeSlot": slot},
        )

    def test_waiting_for_a_taken_slot_is_saved_once(self):
        first = self.join(self.other_resident)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json["waitlistEntry"]["timeSlot"], "10:00-12:00")
        self.assertEqual(self.join(self.other_resident).status_code, 409)
        listed = self.client.get("/api/reservations/waitlist", headers=self.headers(self.other_resident))
        self.assertEqual(len(listed.json["waitlist"]), 1)
        # Cada quien ve solo su lista.
        other = self.client.get("/api/reservations/waitlist", headers=self.headers(self.resident))
        self.assertEqual(other.json["waitlist"], [])

    def test_a_free_slot_cannot_be_waited_for(self):
        response = self.join(self.other_resident, slot="14:00-16:00")
        self.assertEqual(response.status_code, 409)
        self.assertIn("libre", response.json["error"])

    def test_only_residents_use_the_waitlist(self):
        self.assertEqual(self.join(self.guard).status_code, 403)

    def test_leaving_the_waitlist(self):
        entry_id = self.join(self.other_resident).json["waitlistEntry"]["id"]
        self.assertEqual(
            self.client.delete(f"/api/reservations/waitlist/{entry_id}", headers=self.headers(self.resident)).status_code,
            404,
        )
        done = self.client.delete(
            f"/api/reservations/waitlist/{entry_id}", headers=self.headers(self.other_resident)
        )
        self.assertEqual(done.status_code, 200)
        self.assertEqual(ReservationWaitlist.query.count(), 0)

    def test_cancelling_the_reservation_warns_who_was_waiting(self):
        self.join(self.other_resident)
        reservation = Reservation.query.one()
        response = self.client.put(
            f"/api/reservations/{reservation.id}/cancel", headers=self.headers(self.resident)
        )
        self.assertEqual(response.status_code, 200)
        warned = Notification.query.filter_by(user_id=self.other_resident.id, title="Se liberó un horario que esperabas")
        self.assertEqual(warned.count(), 1)
        self.assertEqual(ReservationWaitlist.query.count(), 0)

    def test_rejecting_the_reservation_also_warns_who_was_waiting(self):
        self.join(self.other_resident)
        reservation = Reservation.query.one()
        response = self.client.put(
            f"/api/reservations/{reservation.id}/status",
            headers=self.headers(self.admin),
            json={"status": "rechazada"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            Notification.query.filter_by(
                user_id=self.other_resident.id, title="Se liberó un horario que esperabas"
            ).count(),
            1,
        )

    def test_approving_does_not_warn_anyone(self):
        self.join(self.other_resident)
        reservation = Reservation.query.one()
        self.client.put(
            f"/api/reservations/{reservation.id}/status",
            headers=self.headers(self.admin),
            json={"status": "aprobada"},
        )
        self.assertEqual(ReservationWaitlist.query.count(), 1)

    def test_nobody_is_warned_when_another_reservation_still_holds_the_slot(self):
        # Una segunda persona pide el mismo horario mientras la primera lo tiene apartado: no puede.
        self.join(self.other_resident)
        reservation = Reservation.query.one()
        # Se agrega a mano una reserva que se cruza con el horario que espera.
        db.session.add(Reservation(
            resident_id=self.other_resident.id, common_area_id=self.area.id, date=self.future_date,
            time_slot="08:00-12:00", status="aprobada",
        ))
        db.session.commit()
        self.client.put(f"/api/reservations/{reservation.id}/cancel", headers=self.headers(self.resident))
        self.assertEqual(
            Notification.query.filter_by(
                user_id=self.other_resident.id, title="Se liberó un horario que esperabas"
            ).count(),
            0,
        )


class ReminderTests(ReservationTestCase):
    def make(self, day, slot, status="aprobada"):
        reservation = Reservation(
            resident_id=self.resident.id, common_area_id=self.area.id, date=day.isoformat(),
            time_slot=slot, status=status,
        )
        db.session.add(reservation)
        db.session.commit()
        return reservation

    def titles(self):
        return [n.title for n in Notification.query.filter_by(user_id=self.resident.id).all()]

    def test_day_before_reminder_is_sent_once(self):
        tomorrow = colombia_today() + timedelta(days=1)
        self.make(tomorrow, "10:00-12:00")
        now = _utc_for(colombia_today(), 9)
        self.assertEqual(alert_reservation_reminders(now), 1)
        db.session.commit()
        self.assertEqual(alert_reservation_reminders(now), 0)
        self.assertEqual(self.titles(), ["Mañana tienes una reserva"])

    def test_hours_before_reminder_only_when_it_is_about_to_start(self):
        today = colombia_today()
        self.make(today, "14:00-16:00")
        self.assertEqual(alert_reservation_reminders(_utc_for(today, 8)), 0)
        self.assertEqual(alert_reservation_reminders(_utc_for(today, 12)), 1)
        db.session.commit()
        self.assertEqual(alert_reservation_reminders(_utc_for(today, 13)), 0)
        self.assertEqual(self.titles(), ["Tu reserva empieza pronto"])

    def test_pending_and_cancelled_reservations_get_no_reminder(self):
        tomorrow = colombia_today() + timedelta(days=1)
        self.make(tomorrow, "10:00-12:00", status="pendiente")
        self.make(tomorrow, "12:00-14:00", status="cancelada")
        self.assertEqual(alert_reservation_reminders(_utc_for(colombia_today(), 9)), 0)

    def test_run_alerts_includes_the_reminders(self):
        self.make(colombia_today() + timedelta(days=1), "10:00-12:00")
        self.assertGreaterEqual(run_alerts(_utc_for(colombia_today(), 9)), 1)


class DayViewTests(ReservationTestCase):
    def test_guard_sees_the_confirmed_reservations_of_the_day(self):
        confirmed = Reservation(
            resident_id=self.resident.id, common_area_id=self.area.id, date=self.future_date,
            time_slot="10:00-12:00", status="aprobada", attendees=12,
        )
        pending = Reservation(
            resident_id=self.other_resident.id, common_area_id=self.area.id, date=self.future_date,
            time_slot="14:00-16:00", status="pendiente",
        )
        db.session.add_all([confirmed, pending])
        db.session.commit()
        response = self.client.get(
            f"/api/reservations/day?date={self.future_date}", headers=self.headers(self.guard)
        )
        self.assertEqual(response.status_code, 200)
        items = response.json["reservations"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["timeSlot"], "10:00-12:00")
        self.assertEqual(items[0]["attendees"], 12)
        self.assertEqual(items[0]["commonAreaName"], "Salón social")

    def test_residents_cannot_open_the_day_view_and_bad_dates_fail(self):
        self.assertEqual(
            self.client.get("/api/reservations/day", headers=self.headers(self.resident)).status_code, 403
        )
        self.assertEqual(
            self.client.get("/api/reservations/day?date=hoy", headers=self.headers(self.guard)).status_code, 400
        )
        # Sin fecha se toma hoy.
        self.assertEqual(
            self.client.get("/api/reservations/day", headers=self.headers(self.admin)).json["date"],
            colombia_today().isoformat(),
        )


if __name__ == "__main__":
    unittest.main()
