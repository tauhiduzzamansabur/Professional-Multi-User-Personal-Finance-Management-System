import re
import smtplib
from urllib.parse import urlsplit
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()


class RegistrationTests(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend", DEBUG=True)
    def test_signup_explains_console_email_is_not_delivered(self):
        response = self.client.post("/signup/", {
            "first_name": "Mina",
            "username": "mina-console",
            "email": "mina-console@example.com",
            "password1": "Safe-Long-Password-2026!",
            "password2": "Safe-Long-Password-2026!",
        })
        self.assertRedirects(response, "/dashboard/")
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_duplicate_signup_can_resend_verification_for_existing_account(self):
        user = User.objects.create_user(
            username="waiting",
            email="waiting@example.com",
            password="Safe-Long-Password-2026!",
            is_active=False,
        )
        response = self.client.post("/signup/", {
            "first_name": "Mina",
            "username": "waiting",
            "email": "waiting@example.com",
            "password1": "Safe-Long-Password-2026!",
            "password2": "Safe-Long-Password-2026!",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/resend-verification/")
        self.assertEqual(User.objects.filter(email="waiting@example.com").count(), 1)

        resent = self.client.post("/resend-verification/", {"email": "WAITING@example.com"})
        self.assertEqual(resent.status_code, 200)
        self.assertContains(resent, "we’ve processed the request")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["waiting@example.com"])
        self.assertFalse(User.objects.get(pk=user.pk).is_active)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend", DEBUG=True)
    def test_resend_console_backend_shows_verification_link_in_browser(self):
        user = User.objects.create_user(
            username="console-resend",
            email="console-resend@example.com",
            password="Safe-Long-Password-2026!",
            is_active=False,
        )

        response = self.client.post("/resend-verification/", {
            "email": user.email,
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Open verification link")
        self.assertContains(response, "/verify-email/")
        verification_url = response.context["verification_url"]
        confirm = self.client.get(verification_url)
        self.assertEqual(confirm.status_code, 200)
        activated = self.client.post(verification_url)
        self.assertEqual(activated.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_resend_verification_does_not_reveal_unknown_email(self):
        response = self.client.post("/resend-verification/", {"email": "unknown@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "If an unverified account uses that email address")
        self.assertEqual(len(mail.outbox), 0)

    @patch("accounts.views.send_mail", side_effect=smtplib.SMTPServerDisconnected("connection closed"))
    def test_signup_keeps_account_and_shows_retry_when_verification_email_fails(self, send_mail_mock):
        response = self.client.post("/signup/", {
            "first_name": "Mina",
            "email": "mina-smtp@example.com",
            "password1": "Safe-Long-Password-2026!",
            "password2": "Safe-Long-Password-2026!",
        })

        self.assertRedirects(response, "/dashboard/")
        user = User.objects.get(email="mina-smtp@example.com")
        self.assertTrue(user.is_active)
        self.assertEqual(user.workspace_memberships.count(), 1)
        send_mail_mock.assert_not_called()

    @patch("accounts.views.send_mail", side_effect=smtplib.SMTPServerDisconnected("connection closed"))
    def test_resend_verification_handles_email_server_disconnect(self, send_mail_mock):
        User.objects.create_user(
            username="waiting-smtp",
            email="waiting-smtp@example.com",
            password="Safe-Long-Password-2026!",
            is_active=False,
        )

        response = self.client.post("/resend-verification/", {
            "email": "waiting-smtp@example.com",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "check the email server settings")
        send_mail_mock.assert_called_once()

    def test_password_reset_post_redirects_to_confirmation_page(self):
        User.objects.create_user(
            username="reset-user",
            email="reset@example.com",
            password="Safe-Long-Password-2026!",
        )
        response = self.client.post("/password-reset/", {"email": "reset@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["reset@example.com"])
        self.assertContains(self.client.get("/password-reset/done/"), "Check your email")
        reset_url = re.search(r"http://testserver/[^\s]+", mail.outbox[0].body).group(0)
        reset_path = urlsplit(reset_url).path
        reset_form = self.client.get(reset_path, follow=True)
        self.assertEqual(reset_form.status_code, 200)
        reset_path = reset_form.request["PATH_INFO"]
        completed = self.client.post(reset_path, {
            "new_password1": "New-Safe-Password-2026!",
            "new_password2": "New-Safe-Password-2026!",
        })
        self.assertRedirects(completed, "/password-reset/complete/")
        user = User.objects.get(username="reset-user")
        self.assertTrue(user.check_password("New-Safe-Password-2026!"))

    @patch("accounts.views.reset_login_attempts")
    def test_signup_creates_a_private_workspace_and_initial_finance_setup(self, reset_attempts):
        response = self.client.post("/signup/", {"first_name": "Mina", "username": "mina", "email": "mina@example.com", "password1": "Safe-Long-Password-2026!", "password2": "Safe-Long-Password-2026!"})
        self.assertRedirects(response, "/dashboard/")
        self.assertEqual(len(mail.outbox), 0)
        user = User.objects.get(username="mina")
        self.assertTrue(user.is_active)
        self.assertEqual(user.workspace_memberships.count(), 1)
        workspace = user.workspace_memberships.get().workspace
        self.assertEqual(workspace.kind, "personal")
        self.assertTrue(workspace.accounts.filter(name="Everyday cash").exists())
        self.assertGreaterEqual(workspace.categories.count(), 6)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        reset_attempts.assert_not_called()

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", DEBUG=True)
    def test_signup_does_not_expose_verification_link_when_using_smtp(self):
        with patch("accounts.views.send_mail", return_value=1):
            response = self.client.post("/signup/", {
                "first_name": "Mina",
                "email": "mina-smtp-success@example.com",
                "password1": "Safe-Long-Password-2026!",
                "password2": "Safe-Long-Password-2026!",
            })

        self.assertRedirects(response, "/dashboard/")

    @patch("accounts.views.reset_login_attempts")
    def test_verified_signup_can_sign_in_with_email_and_original_password(self, reset_attempts):
        signup = self.client.post("/signup/", {
            "first_name": "Mina",
            "email": "mina-verified@example.com",
            "password1": "Safe-Long-Password-2026!",
            "password2": "Safe-Long-Password-2026!",
        })
        user = User.objects.get(email="mina-verified@example.com")
        self.assertRedirects(signup, "/dashboard/")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        reset_attempts.assert_not_called()
        dashboard = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        transactions = self.client.get(reverse("transactions"))
        self.assertEqual(transactions.status_code, 200)

        self.client.logout()
        signed_in = self.client.post("/login/", {
            "username": "MINA-VERIFIED@example.com",
            "password": "Safe-Long-Password-2026!",
        })

        self.assertEqual(signed_in.status_code, 302)
        self.assertEqual(signed_in["Location"], reverse("dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_login_error_explains_password_reset_and_verification_link(self):
        response = self.client.post("/login/", {
            "username": "unknown@example.com",
            "password": "wrong-password",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The verification link only activates your account")
        self.assertContains(response, "reset it here")
        self.assertContains(response, "resend the verification email")

    def test_correct_password_for_unverified_account_shows_verification_recovery(self):
        User.objects.create_user(
            username="pending-verification",
            email="pending-verification@example.com",
            password="Safe-Long-Password-2026!",
            is_active=False,
        )

        response = self.client.post("/login/", {
            "username": "pending-verification@example.com",
            "password": "Safe-Long-Password-2026!",
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/dashboard/")
        self.assertTrue(User.objects.get(username="pending-verification").is_active)

    def test_signup_does_not_require_a_username_and_generates_a_unique_one(self):
        response = self.client.post("/signup/", {
            "first_name": "Mina",
            "email": "mina@example.com",
            "password1": "Safe-Long-Password-2026!",
            "password2": "Safe-Long-Password-2026!",
        })
        self.assertRedirects(response, "/dashboard/")
        self.assertEqual(User.objects.get(email="mina@example.com").username, "mina")

        self.client.logout()
        second_response = self.client.post("/signup/", {
            "first_name": "Mina Two",
            "email": "mina@another.example",
            "password1": "Safe-Long-Password-2026!",
            "password2": "Safe-Long-Password-2026!",
        })
        self.assertEqual(second_response.status_code, 302)
        self.assertTrue(User.objects.filter(username="mina-2").exists())

    def test_login_accepts_email_and_existing_username(self):
        user = User.objects.create_user(
            username="email-login",
            email="email-login@example.com",
            password="Safe-Long-Password-2026!",
        )
        email_login = self.client.post("/login/", {
            "username": "EMAIL-LOGIN@example.com",
            "password": "Safe-Long-Password-2026!",
        })
        self.assertEqual(email_login.status_code, 302)
        self.assertEqual(email_login["Location"], reverse("dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

        self.client.logout()
        username_login = self.client.post("/login/", {
            "username": "email-login",
            "password": "Safe-Long-Password-2026!",
        })
        self.assertEqual(username_login.status_code, 302)
        self.assertEqual(username_login["Location"], reverse("dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    @override_settings(AXES_FAILURE_LIMIT=2, AXES_COOLOFF_TIME=1)
    def test_repeated_failed_logins_are_rate_limited(self):
        User.objects.create_user(username="locked", email="locked@example.com", password="Safe-Long-Password-2026!")
        client = self.client
        client.post("/login/", {"username": "locked", "password": "wrong-password"})
        client.post("/login/", {"username": "locked", "password": "wrong-password"})
        blocked = client.post("/login/", {"username": "locked", "password": "Safe-Long-Password-2026!"})
        self.assertEqual(blocked.status_code, 429)