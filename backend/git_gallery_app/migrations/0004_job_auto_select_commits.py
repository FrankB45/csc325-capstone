from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("git_gallery_app", "0003_comparison"),
    ]

    operations = [
        migrations.AddField(
            model_name="job",
            name="auto_select_commits",
            field=models.BooleanField(default=False),
        ),
    ]
