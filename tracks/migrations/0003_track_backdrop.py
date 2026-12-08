from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tracks", "0002_search_indexes"),
    ]

    operations = [
        migrations.AddField(
            model_name="track",
            name="backdrop",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
    ]
