"""A block a template keeps for a role: {% editable "key" role="owner" %}."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("karni_site", "0003_block_newer_html"),
    ]

    operations = [
        migrations.AddField(
            model_name="block",
            name="role",
            field=models.CharField(
                blank=True,
                editable=False,
                help_text="The role a template keeps this block for: only its holders change it.",
                max_length=150,
                verbose_name="only for",
            ),
        ),
    ]
