import logging
import smtplib

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.shortcuts import get_current_site
from django.core.mail import send_mail
from django.contrib.auth.views import PasswordResetView
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.http import require_http_methods
from django.conf import settings
from django.contrib.auth import get_user_model

from axes.utils import reset as reset_login_attempts

from .forms import ResendVerificationForm, SignUpForm
from workspaces.services import create_personal_workspace

User = get_user_model()
logger = logging.getLogger(__name__)


class AccountPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/password_reset_email.txt"
    reset_url = None

    def form_valid(self, form):
        email = form.cleaned_data["email"].strip().lower()
        user = User.objects.filter(email__iexact=email).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            path = reverse("password_reset_confirm", kwargs={"uidb64": uid, "token": token})
            self.reset_url = self.request.build_absolute_uri(path)
            send_mail(
                subject="Reset your HisabTrack password",
                message=f"Use this link to set a new password: {self.reset_url}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
        return render(
            self.request,
            "accounts/password_reset_done.html",
            {
                "reset_url": (
                    self.reset_url
                    if settings.DEBUG
                    and settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend"
                    else None
                ),
            },
        )


def _send_verification_email(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    verify_url = request.build_absolute_uri(reverse("verify_email", kwargs={"uidb64": uid, "token": token}))
    try:
        send_mail(
            subject="Verify your HisabTrack email",
            message=f"Hi {user.first_name}, confirm your email address to activate your account: {verify_url}",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )
    except (OSError, smtplib.SMTPException):
        logger.exception("Unable to send verification email to user %s", user.pk)
        return False, None
    local_verification_url = (
        verify_url
        if settings.DEBUG
        and settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend"
        else None
    )
    return True, local_verification_url


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.is_active = True
        user.save()
        workspace = create_personal_workspace(user)
        request.session["active_workspace_id"] = workspace.pk
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("dashboard")
    return render(request, "accounts/signup.html", {"form": form})


@require_http_methods(["GET", "POST"])
def resend_verification(request):
    form = ResendVerificationForm(request.POST or None)
    submitted = request.method == "POST" and form.is_valid()
    verification_url = None
    if submitted:
        user = User.objects.filter(email__iexact=form.cleaned_data["email"], is_active=False).first()
        if user:
            _, verification_url = _send_verification_email(request, user)
    return render(request, "accounts/resend_verification.html", {
        "form": form,
        "submitted": submitted,
        "verification_url": verification_url,
        "email_uses_console_backend": settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend",
    })


@require_http_methods(["GET", "POST"])
def verify_email(request, uidb64, token):
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        user = get_object_or_404(User, pk=user_id, is_active=False)
    except (TypeError, ValueError, OverflowError):
        user = None
    if user is None or not default_token_generator.check_token(user, token):
        return render(request, "accounts/verification_result.html", {"valid": False}, status=400)
    if request.method == "POST":
        user.is_active = True
        user.save(update_fields=["is_active"])
        reset_login_attempts(username=user.username)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, "Email verified. Your HisabTrack account is active.")
        return redirect("dashboard")
    return render(request, "accounts/verify_email.html", {"user": user, "uidb64": uidb64, "token": token})


@login_required
def profile(request):
    if request.method == "POST":
        request.user.first_name = request.POST.get("first_name", "").strip()[:150]
        request.user.preferred_currency = request.POST.get("preferred_currency", "USD")[:3].upper()
        request.user.save(update_fields=["first_name", "preferred_currency"])
        messages.success(request, "Profile settings updated.")
        return redirect("profile")
    return render(request, "accounts/profile.html")