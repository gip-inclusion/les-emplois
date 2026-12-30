import django.contrib.postgres.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("insertion", "0037_delete_genericreferenceitem"),
    ]

    operations = [
        migrations.AddField(
            model_name="service",
            name="funding_labels",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(), blank=True, default=list, size=None, verbose_name="financeurs"
            ),
        ),
        migrations.RunSQL(
            """
            UPDATE insertion_service
            SET funding_labels = ARRAY(SELECT jsonb_array_elements_text(extra -> 'funding_labels'))
            WHERE jsonb_typeof(extra -> 'funding_labels') = 'array'
            """,
            migrations.RunSQL.noop,
            elidable=True,
        ),
    ]
