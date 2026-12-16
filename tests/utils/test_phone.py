import pytest
from bs4 import BeautifulSoup
from django import forms

from itou.utils.phone import CustomSplitPhoneNumberField, normalize_phone_number


INVALID_PHONE_ERROR = "Saisissez un numéro de téléphone valide, par exemple 01 23 45 67 89."


class PhoneForm(forms.Form):
    phone = CustomSplitPhoneNumberField()


class OptionalShortPhoneForm(forms.Form):
    phone = CustomSplitPhoneNumberField(required=False, max_length=10)


@pytest.mark.parametrize(
    "phone,expected",
    [
        ("", None),
        ("0601901570", "0601901570"),
        ("06 01 90 15 70", "0601901570"),
        ("+33601901570", "0601901570"),
        ("+33 6 01 90 15 70", "0601901570"),
        ("0033601901570", "0601901570"),
        ("123", None),
        ("+336019015701", None),
    ],
)
def test_normalize_phone_number(phone, expected):
    assert normalize_phone_number(phone) == expected


@pytest.mark.parametrize(
    "region,number,expected",
    [
        ("FR", "06 01 90 15 70", "+33 6 01 90 15 70"),
        ("FR", "06.01.90.15.70", "+33 6 01 90 15 70"),
        ("FR", "+33 6 01 90 15 70", "+33 6 01 90 15 70"),
        ("FR", "+33 (0)6 01 90 15 70", "+33 6 01 90 15 70"),
        ("FR", "0033 (0)6 01 90 15 70", "+33 6 01 90 15 70"),
        ("FR", "00 33 6 01 90 15 70", "+33 6 01 90 15 70"),
        ("RE", "0692 12 34 56", "+262 692 12 34 56"),
        ("RE", "+262 692 12 34 56", "+262 692 12 34 56"),
        # DROM/overseas numbers with the default prefix.
        ("GP", "0590 12 34 56", "+590 590 12 34 56"),
        ("YT", "0269 61 23 45", "+262 269 61 23 45"),
        # No national format with 10 digits: E.164.
        ("NC", "75 12 34", "+687 75.12.34"),
        ("FR", "+687 75 12 34", "+687 75.12.34"),
        ("PF", "87 12 34 56", "+689 87 12 34 56"),
        # Extensions are accepted.
        ("FR", "06 01 90 15 70 x12", "+33 6 01 90 15 70 ext. 12"),
        ("FR", "06 01 90 15 70 ext. 12", "+33 6 01 90 15 70 ext. 12"),
        ("FR", "0601901570#12", "+33 6 01 90 15 70 ext. 12"),
        # Foreign numbers are still accepted if correctly formatted
        ("FR", "+32 470 12 34 56", "+32 470 12 34 56"),
    ],
)
def test_custom_split_phone_number_field(region, number, expected):
    form = PhoneForm({"phone_0": region, "phone_1": number})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["phone"] == expected

    # Try directly reproviding the cleaned_data to the same form
    # (this is currently done by our wizards)
    reloaded_form = PhoneForm({"phone": form.cleaned_data["phone"]})
    assert reloaded_form.is_valid()
    assert reloaded_form.cleaned_data == form.cleaned_data


@pytest.mark.parametrize(
    "region,number,error",
    [
        ("FR", "", "Ce champ est obligatoire."),
        ("FR", "abc", INVALID_PHONE_ERROR),
        ("FR", "123", INVALID_PHONE_ERROR),
        ("FR", "06 01 90 15 7", INVALID_PHONE_ERROR),
        ("FR", "0692 12 34 56", INVALID_PHONE_ERROR),
        # Only specific (i.e. FT) short numbers are allowed.
        ("FR", "3646", INVALID_PHONE_ERROR),
        ("FR", "15", INVALID_PHONE_ERROR),
        ("FR", "+33 3949", INVALID_PHONE_ERROR),
        # Foreign extensions are not accepted in prefix field
        ("BE", "0470 12 34 56", "Sélectionnez un choix valide. BE n’en fait pas partie."),
        # Invalid extension format
        ("FR", "06 01 90 15 70 poste 12", INVALID_PHONE_ERROR),
    ],
)
def test_custom_split_phone_number_field_errors(region, number, error):
    form = PhoneForm({"phone_0": region, "phone_1": number})
    assert form.errors == {"phone": [error]}


def test_custom_split_phone_number_field_optional_and_max_length():
    form = OptionalShortPhoneForm({"phone_0": "FR", "phone_1": ""})
    assert form.is_valid()
    assert form.cleaned_data["phone"] == ""

    form = OptionalShortPhoneForm({"phone_0": "PF", "phone_1": "87 12 34 56"})
    assert form.errors == {
        "phone": [
            "Assurez-vous que le numéro de téléphone n’ait pas plus de 10 caractères, “87 12 34 56” en contient 11."
        ]
    }


@pytest.mark.parametrize(
    "initial,region,number",
    [
        ("0612345678", "FR", "06 12 34 56 78"),
        ("+33612345678", "FR", "06 12 34 56 78"),
        ("06 12 34 56 78", "FR", "06 12 34 56 78"),
        ("0692123456", "FR", "0692123456"),  # Invalid french number, region should be RE
        ("+687751234", "NC", "75.12.34"),
        ("3949", "FR", "3949"),
        # Legacy data is displayed as is, allowing the user to fix it.
        ("06 12 34 56 78 (bureau)", "FR", "06 12 34 56 78 (bureau)"),
        ("", "FR", None),
    ],
)
def test_custom_split_phone_number_field_initial(initial, region, number):
    form = PhoneForm(initial={"phone": initial})
    soup = BeautifulSoup(str(form["phone"]), "html.parser")
    assert soup.select_one("select[name=phone_0] option[selected]")["value"] == region
    assert soup.select_one("input[name=phone_1]").get("value") == number
