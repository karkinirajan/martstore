from django.db import models


class Enquiry(models.Model):
    """A message from the platform's contact page, kept even when no email can be sent."""

    name = models.CharField(max_length=80)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    message = models.TextField(max_length=3000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name_plural = "enquiries"

    def __str__(self):
        return f"{self.name}, {self.created_at:%d %b %Y}"
