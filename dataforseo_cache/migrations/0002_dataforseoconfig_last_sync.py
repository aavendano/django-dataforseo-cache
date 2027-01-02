from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dataforseo_cache", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="dataforseoconfig",
            name="last_sync_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="última sincronización"),
        ),
        migrations.AddField(
            model_name="dataforseoconfig",
            name="last_sync_summary",
            field=models.TextField(blank=True, verbose_name="resultado de la última sincronización"),
        ),
    ]
