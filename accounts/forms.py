from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import get_user_model

from .models import StudentProfile
from announcements.models import Announcement


User = get_user_model()


class RegisterForm(UserCreationForm):

    email = forms.EmailField(required=True)

    first_name = forms.CharField(
        max_length=150,
        required=True
    )

    last_name = forms.CharField(
        max_length=150,
        required=False
    )

    class Meta:
        model = User

        fields = [
            "first_name",
            "last_name",
            "username",
            "email",
            "password1",
            "password2"
        ]


class StudentProfileForm(forms.ModelForm):

    skills = forms.CharField(
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={
            "rows": 3,
            "placeholder": "Python, SQL, Django, Machine Learning"
        })
    )

    interests = forms.CharField(
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={
            "rows": 3,
            "placeholder": "AI, Data Analytics, Software Development"
        })
    )

    preferred_categories = forms.MultipleChoiceField(
        choices=Announcement.CATEGORY_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False
    )

    class Meta:

        model = StudentProfile

        fields = [
            "college",
            "branch",
            "cgpa",
            "graduation_batch",
            "skills",
            "interests",
            "preferred_categories"
        ]

        widgets = {
            "cgpa": forms.NumberInput(attrs={
                "step": "0.01"
            })
        }

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["branch"].required = True
        self.fields["cgpa"].required = True
        self.fields["graduation_batch"].required = True

        if self.instance.pk:

            self.initial["skills"] = ", ".join(
                self.instance.skills or []
            )

            self.initial["interests"] = ", ".join(
                self.instance.interests or []
            )

    def clean_skills(self):

        skills = self.cleaned_data["skills"]

        return list(dict.fromkeys(
            skill.strip()
            for skill in skills.split(",")
            if skill.strip()
        ))

    def clean_interests(self):

        interests = self.cleaned_data["interests"]

        return list(dict.fromkeys(
            interest.strip()
            for interest in interests.split(",")
            if interest.strip()
        ))