
# Create your models here.
from django.db import models
from django.conf import settings
from django.core.validators import (
    MinValueValidator,
    MaxValueValidator
)


class StudentProfile(models.Model):

    BRANCH_CHOICES = [
        ("CSE", "Computer Science and Engineering"),
        ("IT", "Information Technology"),
        ("ECE", "Electronics and Communication"),
        ("EEE", "Electrical and Electronics"),
        ("Mechanical", "Mechanical Engineering"),
        ("Civil", "Civil Engineering"),
        ("AI&ML", "Artificial Intelligence and ML"),
        ("Data Science", "Data Science"),
        ("Other", "Other"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile"
    )

    college = models.CharField(
        max_length=200,
        blank=True
    )

    branch = models.CharField(
        max_length=50,
        choices=BRANCH_CHOICES,
        blank=True
    )

    cgpa = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(10)
        ]
    )

    graduation_batch = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[
            MinValueValidator(2000),
            MaxValueValidator(2100)
        ]
    )

    skills = models.JSONField(
        default=list,
        blank=True
    )

    interests = models.JSONField(
        default=list,
        blank=True
    )

    preferred_categories = models.JSONField(
        default=list,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.user.username