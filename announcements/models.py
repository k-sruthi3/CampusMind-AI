from django.db import models
from django.conf import settings
from django.core.validators import (
    MinValueValidator,
    MaxValueValidator,
    FileExtensionValidator
)


class Announcement(models.Model):

    CATEGORY_CHOICES = [
        ("Placement", "Placement"),
        ("Internship", "Internship"),
        ("Examination", "Examination"),
        ("Hackathon", "Hackathon"),
        ("Scholarship", "Scholarship"),
        ("Workshop", "Workshop"),
        ("Academic", "Academic"),
        ("General Notice", "General Notice"),
    ]

    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("review", "Pending Review"),
        ("published", "Published"),
        ("archived", "Archived"),
    ]

    ORIGIN_CHOICES = [
        ("real", "Real"),
        ("synthetic", "Synthetic"),
        ("unknown", "Unknown"),
    ]

    title = models.CharField(max_length=250)

    description = models.TextField()

    category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        blank=True,
        db_index=True
    )

    predicted_category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        blank=True
    )

    source = models.CharField(
        max_length=250,
        blank=True
    )

    source_url = models.URLField(
        max_length=500,
        blank=True
    )

    data_origin = models.CharField(
        max_length=20,
        choices=ORIGIN_CHOICES,
        default="unknown"
    )

    legacy_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True
    )

    event_id = models.CharField(
        max_length=100,
        blank=True,
        db_index=True
    )

    company = models.CharField(
        max_length=200,
        blank=True
    )

    job_role = models.CharField(
        max_length=200,
        blank=True
    )

    minimum_cgpa = models.DecimalField(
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
        blank=True
    )

    eligible_branches = models.JSONField(
        default=list,
        blank=True
    )

    application_deadline = models.DateField(
        null=True,
        blank=True,
        db_index=True
    )

    stipend = models.CharField(
        max_length=200,
        blank=True
    )

    duration = models.CharField(
        max_length=100,
        blank=True
    )

    location = models.CharField(
        max_length=200,
        blank=True
    )

    extraction_metadata = models.JSONField(
        default=dict,
        blank=True
    )

    published_date = models.DateField(
        null=True,
        blank=True
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="draft",
        db_index=True
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_announcements"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    @property
    def combined_text(self):
        return f"{self.title} {self.description}"

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class AnnouncementDocument(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("processed", "Processed"),
        ("failed", "Failed"),
    ]

    announcement = models.ForeignKey(
        Announcement,
        on_delete=models.CASCADE,
        related_name="documents"
    )

    file = models.FileField(
        upload_to="announcement_documents/",
        validators=[
            FileExtensionValidator(
                allowed_extensions=["pdf"]
            )
        ]
    )

    original_filename = models.CharField(
        max_length=255,
        blank=True
    )

    extracted_text = models.TextField(blank=True)

    processing_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_filename or self.file.name
class AnnouncementRelationship(models.Model):

    REVIEW_CHOICES = [
        ("pending", "Pending Review"),
        ("confirmed", "Confirmed"),
        ("dismissed", "Dismissed"),
    ]

    first_announcement = models.ForeignKey(
        Announcement,
        on_delete=models.CASCADE,
        related_name="relationships_as_first"
    )

    second_announcement = models.ForeignKey(
        Announcement,
        on_delete=models.CASCADE,
        related_name="relationships_as_second"
    )

    similarity_score = models.FloatField(
        validators=[
            MinValueValidator(-1),
            MaxValueValidator(1)
        ]
    )

    relationship_type = models.CharField(
        max_length=100
    )

    changes = models.JSONField(
        default=list,
        blank=True
    )

    review_status = models.CharField(
        max_length=20,
        choices=REVIEW_CHOICES,
        default="pending"
    )

    detected_at = models.DateTimeField(auto_now_add=True)

    class Meta:

        constraints = [

            models.UniqueConstraint(
                fields=[
                    "first_announcement",
                    "second_announcement"
                ],
                name="unique_announcement_relationship"
            ),

            models.CheckConstraint(
                condition=models.Q(
                    first_announcement_id__lt=models.F(
                        "second_announcement_id"
                    )
                ),
                name="ordered_announcement_pair"
            )

        ]

    def __str__(self):
        return self.relationship_type

class Bookmark(models.Model):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookmarks"
    )

    announcement = models.ForeignKey(
        Announcement,
        on_delete=models.CASCADE,
        related_name="bookmarks"
    )

    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:

        constraints = [

            models.UniqueConstraint(
                fields=["user", "announcement"],
                name="unique_user_bookmark"
            )

        ]

        ordering = ["-saved_at"]

    def __str__(self):
        return f"{self.user.username} - {self.announcement.title}"


class Notification(models.Model):

    TYPE_CHOICES = [
        ("deadline", "Deadline Reminder"),
        ("eligibility", "Eligibility Alert"),
        ("update", "Announcement Update"),
        ("general", "General Notification"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications"
    )

    announcement = models.ForeignKey(
        Announcement,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    title = models.CharField(max_length=200)

    message = models.TextField()

    notification_type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
        default="general"
    )

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


