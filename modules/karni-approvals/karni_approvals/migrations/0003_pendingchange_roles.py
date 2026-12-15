"""The approver roles of the row a change is about, when the model gives them per row."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("karni_approvals", "0002_index_filtered_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="pendingchange",
            name="roles",
            field=models.JSONField(
                blank=True,
                default=list,
                help_text="The approver roles of this row when the change was proposed, when the "
                "model gives them per row (approver_roles names a method). Empty: the model's own.",
            ),
        ),
    ]
