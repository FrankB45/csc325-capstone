from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("git_gallery_app", "0005_alter_job_captures"),
    ]

    operations = [
        migrations.AddField(
            model_name="job",
            name="last_selected_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
