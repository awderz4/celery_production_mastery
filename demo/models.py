from django.db import models

class ProcessedInvoice(models.Model):
    invoice_id = models.CharField(max_length=64, unique=True)
    processed_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='pending')

    def __str__(self):
        return f"Invoice {self.invoice_id} ({self.status})"
