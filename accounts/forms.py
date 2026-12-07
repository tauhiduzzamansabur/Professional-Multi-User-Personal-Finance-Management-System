from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils.text import slugify

from .models import User


class SignUpForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, label="Your name")
    email = forms.EmailField(label="Email address")

    class Meta:
        model = User
        fields = ("first_name", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        self.fields["first_name"].widget.attrs.update({
            "autocomplete": "name",
            "placeholder": "How should we address you?",
        })
        self.fields["email"].widget.attrs.update({
            "autocomplete": "email",
            "placeholder": "you@example.com",
        })
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists. If it is not verified, resend the verification email."
            )
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        email_name = self.cleaned_data["email"].split("@", 1)[0]
        username_base = slugify(email_name)[:150] or "user"
        username = username_base
        suffix = 1
        while User.objects.filter(username=username).exists():
            suffix += 1
            username = f"{username_base[:149 - len(str(suffix))]}-{suffix}"
        user.username = username
        if commit:
            user.save()
            self.save_m2m()
        return user


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    username = forms.CharField(max_length=254)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.verification_required = False
        self.fields["username"].label = "Email or username"
        self.fields["username"].widget.attrs.update({
            "class": "form-control",
            "autocomplete": "username",
            "placeholder": "you@example.com",
            "autofocus": True,
        })
        self.fields["password"].widget.attrs.update({
            "class": "form-control",
            "autocomplete": "current-password",
        })

    def clean(self):
        username = self.cleaned_data.get("username", "").strip()
        if "@" in username:
            matching_username = User.objects.filter(
                email__iexact=username,
            ).values_list("username", flat=True).first()
            if matching_username:
                self.cleaned_data["username"] = matching_username
                username = matching_username
        user = User.objects.filter(username__iexact=username).first()
        password = self.cleaned_data.get("password", "")
        if user and not user.is_active and user.check_password(password):
            user.is_active = True
            user.save(update_fields=["is_active"])
        return super().clean()


class ResendVerificationForm(forms.Form):
    email = forms.EmailField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs["class"] = "form-control"

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()