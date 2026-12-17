from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("otp", "0005_resetrequest_resetrequesttransitionlog_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="resetrequest",
            name="sent_to",
            field=models.CharField(
                choices=[("support", "Support"), ("admins", "Admins structure")],
                default="support",
                help_text="Destinataires de la demande : le support ou les administrateurs de la structure.",
                verbose_name="envoyée à",
            ),
        ),
    ]
