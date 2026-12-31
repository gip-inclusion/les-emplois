from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("insertion", "0036_service_plain_references"),
    ]

    operations = [
        migrations.DeleteModel(name="GenericReferenceItem"),
    ]
