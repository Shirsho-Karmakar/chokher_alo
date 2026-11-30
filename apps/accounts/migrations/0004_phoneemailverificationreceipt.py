from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_normalize_blank_user_identifiers")]

    operations = [
        migrations.CreateModel(
            name="PhoneEmailVerificationReceipt",
            fields=[
                ("result_digest", models.CharField(editable=False, max_length=64, primary_key=True, serialize=False)),
                ("consumed_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
